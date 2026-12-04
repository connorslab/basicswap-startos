"""Integration checks for the StartOS browser proxy, with disposable local backends."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from runtime import gateway


class GatewayTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.state = Path(self.directory.name)
        (self.state / "data").mkdir()
        (self.state / "allowed-origins").write_text("https://example.local:65432\n")
        (self.state / "data/basicswap.json").write_text(json.dumps({"client_auth_hash": "configured"}))
        self.headers = {"Host": "example.local:65432", "Origin": "https://example.local:65432"}

        async def heartbeat(req):
            if req.cookies.get("basicswap_session_id") == "expired":
                return web.json_response({"success": False})
            signed_in = (req.cookies.get("bsx") == "good"
                         or req.cookies.get("basicswap_session_id") == "valid")
            return web.json_response({"success": signed_in}, status=200 if signed_in else 401)

        async def wallet(req):
            return web.json_response({
                "cookie": req.cookies.get("bsx"), "origin": req.headers.get("Origin"),
                "proto": req.headers.get("X-Forwarded-Proto"),
            })

        async def updates(req):
            sock = web.WebSocketResponse()
            await sock.prepare(req)
            await sock.send_str("ready")
            async for msg in sock:
                await sock.send_str(msg.data)
            return sock

        upstream_app = web.Application()
        upstream_app.router.add_post("/json/heartbeat", heartbeat)
        upstream_app.router.add_get("/wallets", wallet)
        upstream_app.router.add_get("/updates", updates)
        upstream = TestServer(upstream_app)
        await upstream.start_server()
        self.addAsyncCleanup(upstream.close)
        root = str(upstream.make_url("/")).rstrip("/")
        patches = patch.multiple(gateway, STATE=self.state, HTTP=root,
                                 WS=root.replace("http:", "ws:") + "/updates")
        patches.start()
        self.addCleanup(patches.stop)
        self.client = TestClient(TestServer(gateway.application()))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def test_pages_and_live_updates_share_one_session(self):
        headers = dict(self.headers, Cookie="bsx=good")
        r = await self.client.get("/wallets", headers=headers)
        self.assertEqual(r.status, 200)
        self.assertEqual(await r.json(), {"cookie": "good", "origin": gateway.HTTP, "proto": "https"})
        async with self.client.session.ws_connect(self.client.make_url("/ws"), headers=headers) as socket:
            self.assertEqual((await socket.receive()).data, "ready")
            await socket.send_str("test")
            self.assertEqual((await socket.receive()).data, "test")

    async def test_anonymous_websocket_and_unrecognized_origins(self):
        from aiohttp import WSServerHandshakeError

        with self.assertRaises(WSServerHandshakeError) as denied:
            await self.client.session.ws_connect(self.client.make_url("/ws"), headers=self.headers)
        self.assertEqual(denied.exception.status, 401)
        for changed in ({"Host": "another.local"}, {"Origin": "https://example.local:8888"}):
            r = await self.client.get("/wallets", headers={**self.headers, **changed})
            self.assertEqual(r.status, 403)

    async def test_missing_auth_or_interface_prevents_access(self):
        config = self.state / "data/basicswap.json"
        config.write_text("{}")
        self.assertEqual((await self.client.get("/wallets", headers=self.headers)).status, 503)
        config.write_text('{"client_auth_hash":"configured"}')
        (self.state/"allowed-origins").unlink()
        self.assertEqual((await self.client.get("/wallets", headers=self.headers)).status, 503)

    async def test_recovery_download_requires_same_origin_post_and_valid_session(self):
        path = "/wallets/recovery-backup"
        valid = dict(self.headers, Cookie="basicswap_session_id=valid")
        encrypted = b"-----BEGIN PGP MESSAGE-----\nfixture\n-----END PGP MESSAGE-----\n"
        with patch.object(gateway.backup_web, "make_backup", return_value=encrypted) as generate:
            for method, headers, status in (
                ("GET", valid, 405),
                ("POST", self.headers, 401),
                ("POST", dict(valid, Cookie="basicswap_session_id=expired"), 401),
                ("POST", {"Host": valid["Host"], "Cookie": valid["Cookie"]}, 403),
                ("POST", dict(valid, Origin="https://unrelated.example"), 403),
                ("POST", {**valid, "Sec-Fetch-Site": "cross-site"}, 403),
            ):
                with self.subTest(headers=headers, method=method):
                    res = await self.client.request(method, path, headers=headers)
                    self.assertEqual(res.status, status)
            self.assertEqual((await self.client.post(path, headers=valid, data=b"unexpected")).status, 400)
            self.assertEqual((await self.client.post(path + "?value=x", headers=valid)).status, 400)
            generate.assert_not_called()
            res = await self.client.post(path, headers=valid)
            self.assertEqual(res.status, 200)
            self.assertEqual(await res.read(), encrypted)
            self.assertIn("attachment", res.headers["Content-Disposition"])
            self.assertIn("no-store", res.headers["Cache-Control"])
            generate.assert_called_once_with()

    async def test_recovery_failure_never_sends_plaintext_or_diagnostics(self):
        path = "/wallets/recovery-backup"
        headers = dict(self.headers, Cookie="basicswap_session_id=valid")
        for options in ({"return_value": b"fixture-sensitive"}, {"side_effect": RuntimeError("fixture-sensitive")}):
            with self.subTest(options=options), patch.object(gateway.backup_web, "make_backup", **options):
                res = await self.client.post(path, headers=headers)
                self.assertEqual(res.status, 503)
                self.assertNotIn(b"fixture-sensitive", await res.read())

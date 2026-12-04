"""Run with the candidate image's Python and PYTHONPATH=/opt/runtime:/opt/basicswap."""
import ssl
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from basicswap.basicswap import BasicSwap
from basicswap.chainparams import Coins
from basicswap.interface.xmr.xmr import XMRInterface
from monero_relay import application


class MoneroProgressTests(unittest.TestCase):
    def test_scan_must_reach_its_daemon(self):
        for height, ready, pct in [(3784001, False, "99.05"), (3820174, False, "99.99"),
                                   (3820175, True, "100.00"), (3820177, True, "100.00")]:
            with self.subTest(height=height):
                info = dict(blocks=3820177, wallet_blocks=height, synced="100.00", locked=False)
                BasicSwap.setMoneroWalletSync(Coins.XMR, info)
                self.assertEqual((info["wallet_synced"], info["synced"]), (ready, pct))
        info = dict(blocks=100, synced="100.00", locked=True)
        BasicSwap.setMoneroWalletSync(Coins.XMR, info)
        self.assertEqual((info["wallet_synced"], info["synced"]), (False, "0.00"))
        info = {"synced": "100.00"}
        BasicSwap.setMoneroWalletSync(Coins.BTC, info)
        self.assertEqual(info, {"synced": "100.00"})

    def test_remote_sync_state(self):
        for height, target, synced, bootstrapping, expected in [
                (200, 0, True, False, 1.0), (200, 0, False, False, 0.9999),
                (100, 200, False, False, 0.5), (200, 200, True, True, 0.25)]:
            with self.subTest(height=height, target=target, synced=synced):
                info = dict(height=height, target_height=target, synchronized=synced,
                            untrusted=bootstrapping, height_without_bootstrap=50)
                interface = SimpleNamespace(coin_type=lambda: Coins.XMR, _rpctimeout=1,
                                            rpc2=lambda name, timeout: info)
                result = XMRInterface.getBlockchainInfo(interface)
                self.assertEqual(result["verificationprogress"], expected)


class MoneroRelayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        key = Path(temp.name) / "key"
        crt = Path(temp.name) / "crt"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                        "-keyout", str(key), "-out", str(crt)], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(crt, key)
        self.trust = ssl.create_default_context(cafile=str(crt))
        self.calls = []
        async def upstream(request):
            self.calls.append((request.path, request.host, request.headers.get("Authorization"),
                               request.headers.get("Cookie")))
            if request.path == "/redirect":
                raise web.HTTPFound("/unexpected")
            return web.Response(body=await request.read(), content_type="application/octet-stream")
        app = web.Application(client_max_size=4*1024*1024)
        app.router.add_post("/{path:.*}", upstream)
        self.server = TestServer(app, host="127.0.0.1")
        await self.server.start_server(ssl=context)
        self.addAsyncCleanup(self.server.close)

    async def client(self, host="localhost", tls=None):
        origin = f"https://{host}:{self.server.port}"
        proxy = TestClient(TestServer(application(origin, tls=tls)))
        await proxy.start_server()
        self.addAsyncCleanup(proxy.close)
        return proxy

    async def test_binary_body_and_fixed_upstream(self):
        proxy = await self.client(tls=self.trust)
        data = bytes(range(256)) * 8192
        resp = await proxy.post("/getblocks.bin", data=data,
                                headers={"Host": "other.invalid", "Authorization": "Bearer test", "Cookie": "a=b"})
        self.assertEqual(resp.status, 200)
        self.assertEqual(await resp.read(), data)
        self.assertEqual(self.calls, [("/getblocks.bin", f"localhost:{self.server.port}", None, None)])
        resp = await proxy.post("/redirect", data=b"")
        self.assertEqual(resp.status, 502)
        self.assertNotIn("/unexpected", [call[0] for call in self.calls])

    async def test_bad_certificate_is_rejected(self):
        for host, tls in [("localhost", None), ("127.0.0.1", self.trust)]:
            with self.subTest(host=host):
                proxy = await self.client(host=host, tls=tls)
                response = await proxy.post("/json_rpc", data=b"{}")
                self.assertEqual(response.status, 502)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()

"""Serve BasicSwap's HTTP UI and authenticated live updates on one StartOS origin."""

import asyncio
import json
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import ClientError, ClientSession, ClientTimeout, DummyCookieJar, WSMsgType, web
from multidict import CIMultiDict
from yarl import URL

if __package__:
    from . import backup_web
else:
    import backup_web


STATE = Path("/data/orderbook")
HTTP = "http://127.0.0.1:12700"
WS = "ws://127.0.0.1:11700"
CLIENT = web.AppKey("client", ClientSession)
HOP_HEADERS = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "proxy-connection", "te", "trailer", "transfer-encoding", "upgrade",
}


def https_origin(value):
    """Compare DNS names, IPv6 and default ports without trusting forwarded schemes."""
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None:
        raise ValueError("Invalid HTTPS origin")
    return parsed.hostname.lower(), parsed.port or 443


def require_browser_origin(request):
    try:
        origins = {
            https_origin(line.strip())
            for line in (STATE / "allowed-origins").read_text().splitlines()
            if line.strip()
        }
        ready = json.loads((STATE / "data/basicswap.json").read_text()).get("client_auth_hash")
    except (OSError, ValueError):
        ready = False
    if not ready or not origins:
        raise web.HTTPServiceUnavailable(text="Waiting for BasicSwap sign-in and the StartOS interface.")
    # StartOS can proxy a hostname to the container or preserve the client Host.
    # Both alternatives must resolve to an exact interface the SDK registered.
    candidates = [request.headers.get("Host", ""), request.headers.get("X-Forwarded-Host", "")]
    matches = set()
    for host in candidates:
        if not host or any(char in host for char in "/?#@,\\"):
            continue
        try:
            matches.add(https_origin("https://" + host))
        except ValueError:
            continue
    allowed = origins.intersection(matches)
    if not allowed:
        raise web.HTTPForbidden(text="Unknown service address.")
    for header in ("Origin", "Referer"):
        if header in request.headers:
            try:
                valid = https_origin(request.headers[header]) in allowed
            except ValueError:
                valid = False
            if not valid:
                raise web.HTTPForbidden(text="Cross-origin request blocked.")


def proxy_headers(headers):
    skip = HOP_HEADERS.union(t.strip().lower() for t in headers.get("Connection", "").split(","))
    return CIMultiDict((k, v) for k, v in headers.items() if k.lower() not in skip)


async def pump(source, destination):
    async for msg in source:
        if msg.type == WSMsgType.TEXT:
            await destination.send_str(msg.data)
        elif msg.type == WSMsgType.BINARY:
            await destination.send_bytes(msg.data)
        else:
            break


async def live_updates(request):
    if request.method != "GET" or "Origin" not in request.headers:
        raise web.HTTPForbidden(text="A signed-in browser session is required.")
    browser = web.WebSocketResponse()
    if not browser.can_prepare(request).ok:
        raise web.HTTPBadRequest(text="Expected a WebSocket upgrade.")
    client = request.app[CLIENT]
    headers = {"Origin": HTTP, "Cookie": request.headers.get("Cookie", ""), "X-Forwarded-Proto": "https"}
    async with client.post(HTTP + "/json/heartbeat", headers=headers, allow_redirects=False) as auth:
        if auth.status != 200:
            raise web.HTTPUnauthorized(text="Sign in to BasicSwap.")
    async with client.ws_connect(WS, origin=HTTP) as upstream:
        await browser.prepare(request)
        tasks = [asyncio.create_task(pump(a, b)) for a, b in ((browser, upstream), (upstream, browser))]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await browser.close()
    return browser


async def serve(request):
    require_browser_origin(request)
    client = request.app[CLIENT]
    try:
        if request.path == "/wallets/recovery-backup":
            return await backup_web.download(request, client, HTTP)
        if request.path == "/ws":
            return await live_updates(request)
        headers = proxy_headers(request.headers)
        for name in list(headers):
            if name.lower().startswith("x-forwarded-") or name.lower() in {
                "host", "origin", "referer", "forwarded", "authorization", "content-length",
            }:
                headers.popall(name, None)
        headers["X-Forwarded-Proto"] = "https"
        if "Origin" in request.headers or "Referer" in request.headers:
            headers["Origin"] = HTTP
        body = await request.read() if request.can_read_body else None
        target = URL(HTTP + request.raw_path, encoded=True)
        async with client.request(request.method, target, headers=headers, data=body,
                                  allow_redirects=False) as upstream:
            outgoing = proxy_headers(upstream.headers)
            outgoing["Cache-Control"] = "private, no-store"
            result = web.StreamResponse(status=upstream.status, headers=outgoing)
            await result.prepare(request)
            async for chunk in upstream.content.iter_chunked(65536):
                await result.write(chunk)
            return result
    except (ClientError, TimeoutError):
        raise web.HTTPBadGateway(text="BasicSwap is reconnecting.") from None


async def lifespan(app):
    async with ClientSession(cookie_jar=DummyCookieJar(), auto_decompress=False,
                             timeout=ClientTimeout(total=120, connect=8)) as client:
        app[CLIENT] = client
        yield


def application():
    app = web.Application(client_max_size=10 * 1024 * 1024)
    app[backup_web.EXPORT_LOCK] = asyncio.Lock()
    app.cleanup_ctx.append(lifespan)
    app.router.add_route("*", "/{path:.*}", serve)
    return app


if __name__ == "__main__":
    web.run_app(application(), host="0.0.0.0", port=12701, access_log=None)

"""Package-private Monero wallet transport to the selected HTTPS daemon."""
import asyncio
import ssl
import sys

import aiohttp
from aiohttp import web
from yarl import URL


PORT = 28182


def application(origin, tls=None):
    target = URL(origin)
    if (target.scheme != "https" or not target.host or target.user is not None
            or target.password is not None or target.raw_path != "/" or target.query_string
            or target.fragment):
        raise ValueError("Expected an HTTPS daemon origin.")
    app = web.Application()
    session_key = web.AppKey("monero_upstream", aiohttp.ClientSession)

    async def session(app):
        timeout = aiohttp.ClientTimeout(total=None, sock_connect=15)
        connector = aiohttp.TCPConnector(ssl=tls or ssl.create_default_context(), limit=8)
        async with aiohttp.ClientSession(connector=connector, timeout=timeout, auto_decompress=False,
                                         skip_auto_headers={"Accept-Encoding"}) as client:
            app[session_key] = client
            yield

    async def forward(request):
        # Only the selected authority can receive requests. Neither absolute-form targets
        # nor redirects can select another origin, and wallet credentials stay local.
        path = request.raw_path
        if not path.startswith("/") or path.startswith("//") or "?" in path or "\\" in path:
            raise web.HTTPBadRequest()
        headers = {key: request.headers[key] for key in ("Content-Type", "Content-Length")
                   if key in request.headers}
        result = None
        try:
            async with request.app[session_key].post(target.with_path(path), data=request.content,
                                                      headers=headers, allow_redirects=False) as reply:
                if 300 <= reply.status < 400:
                    raise web.HTTPBadGateway()
                headers = {key: reply.headers[key] for key in ("Content-Type", "Content-Length", "Content-Encoding")
                           if key in reply.headers}
                result = web.StreamResponse(status=reply.status, headers=headers)
                await result.prepare(request)
                async for chunk in reply.content.iter_chunked(64 * 1024):
                    await result.write(chunk)
                await result.write_eof()
                return result
        except (aiohttp.ClientError, asyncio.TimeoutError):
            if result is not None and result.prepared and request.transport is not None:
                request.transport.close()
                return result
            raise web.HTTPBadGateway() from None

    app.cleanup_ctx.append(session)
    app.router.add_post("/{rpc_path:.*}", forward)
    return app


if __name__ == "__main__":
    web.run_app(application(sys.argv[1]), host="127.0.0.1", port=PORT, print=None, access_log=None)

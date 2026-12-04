"""Download a wallet recovery file encrypted for the appliance owner."""

import asyncio
from urllib.parse import urlsplit

from aiohttp import ClientTimeout, ContentTypeError, web


EXPORT_LOCK = web.AppKey("recovery_export_lock", asyncio.Lock)


def make_backup():
    from recovery import encrypted_backup

    return encrypted_backup()


def same_origin(request):
    origin = urlsplit(request.headers.get("Origin", ""))
    if (origin.scheme not in ("http", "https") or not origin.hostname
            or origin.username is not None or origin.password is not None
            or origin.path or origin.query or origin.fragment):
        return False
    default = 443 if origin.scheme == "https" else 80
    for header in ("Host", "X-Forwarded-Host"):
        host = request.headers.get(header, "")
        if not host or any(ch in host for ch in "/?#@,\\"):
            continue
        target = urlsplit("//" + host)
        if (origin.hostname, origin.port or default) == (target.hostname, target.port or default):
            return request.headers.get("Sec-Fetch-Site", "same-origin") == "same-origin"
    return False


async def download(request, client, upstream):
    if request.method != "POST":
        raise web.HTTPMethodNotAllowed(request.method, ["POST"])
    # The platform gateway has already verified its configured origins. Limit
    # this download to the address actually used for this browser request.
    try:
        allowed = same_origin(request)
    except ValueError:
        allowed = False
    if not allowed:
        raise web.HTTPForbidden(text="Open Wallets on this device to download a backup.")
    if request.query_string or request.can_read_body:
        raise web.HTTPBadRequest(text="This download takes no input.")
    if not request.cookies.get("basicswap_session_id"):
        raise web.HTTPUnauthorized(text="Sign in to BasicSwap.")
    headers = {"Cookie": request.headers["Cookie"], "Origin": upstream}
    async with client.post(upstream + "/json/heartbeat", headers=headers,
                           allow_redirects=False, timeout=ClientTimeout(total=5)) as auth:
        try:
            reply = await auth.json() if auth.status == 200 else None
        except (ValueError, ContentTypeError):
            reply = None
        if not isinstance(reply, dict) or reply.get("success") is not True:
            raise web.HTTPUnauthorized(text="Sign in to BasicSwap.")

    lock = request.app[EXPORT_LOCK]
    if lock.locked():
        raise web.HTTPTooManyRequests(text="A recovery backup is already being prepared.")
    async with lock:
        try:
            ciphertext = await asyncio.to_thread(make_backup)
        except (OSError, ValueError, RuntimeError):
            raise web.HTTPServiceUnavailable(text="The recovery backup is unavailable. Check the service status.") from None
    if not ciphertext.startswith(b"-----BEGIN PGP MESSAGE-----"):
        raise web.HTTPServiceUnavailable(text="The recovery backup is unavailable.")
    return web.Response(body=ciphertext, content_type="application/octet-stream", headers={
        "Content-Disposition": 'attachment; filename="basicswap-wallet-recovery.asc"',
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    })

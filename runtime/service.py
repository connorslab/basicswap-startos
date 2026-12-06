"""BasicSwap lifecycle, native web authentication and operator actions."""
import base64
import fcntl
import json
import os
import re
import secrets
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from basicswap.util.rfc2440 import verify_rfc2440_password
from monero_relay import PORT as MONERO_RELAY_PORT
from recovery import show_recovery
from setup_wallets import (CONFIG, DATA, PYTHON, READY, ROOT, WALLET_PASS, WEB_PASS,
                          add_draft_wallets, atomic_file, configure, endpoint, initialize, read_password, verified_height)

BASE = "http://127.0.0.1:12700"


def open_private_web(path, password=None, data=None, form=False, timeout=15):
    key = read_password(WEB_PASS) if password is None else password
    hdr = {"Authorization": "Basic " + base64.b64encode(("operator:" + key).encode()).decode(),
           "Origin": BASE}
    body = None
    if data is not None:
        if form:
            hdr["Content-Type"] = "application/x-www-form-urlencoded"
            body = urllib.parse.urlencode(data).encode()
        else:
            hdr["Content-Type"] = "application/json"
            body = json.dumps(data).encode()
    req = urllib.request.Request(BASE + path, data=body, headers=hdr)
    return urllib.request.urlopen(req, timeout=timeout)


def api(path, payload=None, timeout=15):
    with open_private_web("/json/" + path, data=payload, timeout=timeout) as response:
        return json.load(response)


def cli(method):
    result = subprocess.run(["/opt/coins/particl/particl-cli", "-datadir=" + str(DATA / "particl"), method],
                            capture_output=True, text=True, timeout=10, check=True)
    return json.loads(result.stdout)


def verify_offline():
    net, chain = cli("getnetworkinfo"), cli("getblockchaininfo")
    if net["networkactive"] or net["connections"] or chain["blocks"] or chain["headers"]:
        raise RuntimeError("Offline Particl wallet isolation check failed.")


def health():
    if not READY.is_file():
        raise RuntimeError("Initializing encrypted wallets.")
    verify_offline()
    with open_private_web("/") as response:
        if response.status != 200:
            raise RuntimeError("Native web UI unavailable.")
    wallet = cli("getwalletinfo")
    if not wallet.get("unlocked_until"):
        print("Wallets locked. Unlock to enable trading.")
        return
    nets = api("networks")
    if len(nets) != 1 or nets[0]["type"] != "nostr" or not nets[0].get("relays_receiving"):
        raise RuntimeError("Waiting for Nostr orderbook relay.")
    coins = api("wallets")
    if (ROOT / "monero-degraded").exists() and "XMR" not in coins:
        raise RuntimeError("BTC/XBT enabled. Monero RPC unavailable at startup; restart after it recovers.")
    for coin in ("BTC", "XBT", "XMR", "LTC", "ETH", "USDC_ARC"):
        info = coins.get(coin, {})
        if coin == "XMR" and not info.get("wallet_synced"):
            raise RuntimeError("Monero wallet scan is behind or unavailable.")
        if (info.get("locked", True) or info.get("expected_seed") is not True
                or float(info.get("synced") or 0) < 99.99):
            raise RuntimeError("Wallet synchronizing: " + coin)
    print("BTC, XBT, XMR, LTC, ETH and USDC (Arc) ready. Nostr connected. Particl wallet offline.")


def unlock():
    password = sys.stdin.readline().rstrip("\r\n")
    if not password or api("unlock", {"password": password}, timeout=120).get("success") is not True:
        raise RuntimeError("Wallet unlock failed.")
    print("Wallets unlocked.")


def rotate():
    lock = (ROOT / ".web-rotation.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    old = read_password(WEB_PASS)
    new = secrets.token_urlsafe(24)
    pending = ROOT / ".web-password.pending"
    atomic_file(pending, new + "\n")
    with open_private_web("/settings", password=old) as response:
        page = response.read().decode()
    match = re.search(r'name="formid" value="([^"]+)"', page)
    if not match:
        raise RuntimeError("Unable to read the native web settings form.")
    form = dict(formid=match[1], apply_client_auth="change", new_password=new, confirm_password=new)
    with open_private_web("/settings", password=old, data=form, form=True) as response:
        response.read()
    if not verify_rfc2440_password(json.loads(CONFIG.read_text())["client_auth_hash"], new):
        raise RuntimeError("Native web password was not changed.")
    os.replace(pending, WEB_PASS)
    print("Web password rotated.")


def has_monero_swaps():
    """Preserve the monitor for any live Monero bid, including a pending acceptance."""
    with sqlite3.connect(f"file:{DATA / 'db.sqlite'}?mode=ro", uri=True) as db:
        return db.execute("""
            SELECT 1 FROM bids b JOIN offers o ON o.offer_id = b.offer_id
            LEFT JOIN bidstates s ON s.state_id = b.state
            WHERE (o.coin_from = 6 OR o.coin_to = 6) AND b.active_ind = 1
              AND (b.in_progress = 1 OR s.in_progress = 1 OR s.swap_ended IS NULL
                   OR (s.swap_ended = 0 AND b.expire_at > ?))
            LIMIT 1
        """, (int(time.time()),)).fetchone() is not None


def native_start_args(start_relay):
    from xbt_upgrade import migrate
    host, port = endpoint()
    validation = ROOT / "verified-xmr-endpoint"
    degraded = ROOT / "monero-degraded"
    if not READY.exists():
        height = verified_height(host, port)
        start_relay(host, port)
        initialize(host, port, height)
        migrate(DATA / 'db.sqlite')
        atomic_file(validation, json.dumps([host, port]))
        return []
    required = (CONFIG, WEB_PASS, WALLET_PASS, DATA / "db.sqlite",
                DATA / "particl/bsx_wallet/wallet.dat", DATA / "monero/wallets/swap_wallet.keys")
    if not all(p.is_file() for p in required):
        raise RuntimeError("Missing wallet state. Restore a complete backup; existing files preserved.")
    migrate(DATA / 'db.sqlite')
    add_draft_wallets()
    try:
        verified_height(host, port)
    except (OSError, ValueError, KeyError, RuntimeError):
        if not validation.is_file():
            raise RuntimeError("Waiting for initial Monero endpoint verification.")
        previous = json.loads(validation.read_text())
        configure(*previous)
        if previous != [host, port]:
            try:
                verified_height(*previous)
            except (OSError, ValueError, KeyError, RuntimeError):
                pass
            else:
                print("New Monero endpoint unavailable; running with the previously verified endpoint.")
                degraded.unlink(missing_ok=True)
                start_relay(*previous)
                return []
        atomic_file(degraded, "unavailable\n")
        if has_monero_swaps():
            print("Monero endpoint unavailable; retaining native retry for an existing Monero swap.")
            start_relay(*previous)
            return []
        print("Monero endpoint unavailable. Starting BTC/XBT; restart to re-enable Monero.")
        return ["--withoutcoin=monero"]
    configure(host, port)
    atomic_file(validation, json.dumps([host, port]))
    degraded.unlink(missing_ok=True)
    start_relay(host, port)
    return []


def start():
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = (ROOT / ".service.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    services = []
    stopping = False

    def stop(_num, _frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    def start_relay(host, port):
        child = subprocess.Popen([PYTHON, "/opt/runtime/monero_relay.py", f"{host}:{port}"])
        services.append(child)
        deadline = time.monotonic() + 10
        while child.poll() is None and time.monotonic() < deadline and not stopping:
            try:
                with socket.create_connection(("127.0.0.1", MONERO_RELAY_PORT), timeout=0.25):
                    return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("Monero wallet transport unavailable.")

    try:
        run_args = native_start_args(start_relay)
        pending = ROOT / ".web-password.pending"
        if pending.is_file() and verify_rfc2440_password(json.loads(CONFIG.read_text())["client_auth_hash"], read_password(pending)):
            os.replace(pending, WEB_PASS)
        services.append(subprocess.Popen([PYTHON, "-m", "basicswap.bin.run", "--mainnet",
                                          "--datadir=" + str(DATA), *run_args]))
        services.append(subprocess.Popen([PYTHON, "/opt/runtime/gateway.py"]))
        while not stopping and all(child.poll() is None for child in services):
            time.sleep(0.5)
        if not stopping:
            raise RuntimeError("BasicSwap or its web gateway exited.")
    finally:
        for child in reversed(services):
            if child.poll() is None:
                child.terminate()
        for child in reversed(services):
            child.wait(timeout=120)


def main():
    os.umask(0o077)
    cmd = sys.argv[1] if len(sys.argv) == 2 else ""
    if cmd in ("web-password", "wallet-password"):
        print(read_password(WEB_PASS if cmd == "web-password" else WALLET_PASS))
    elif cmd == "recovery-phrase":
        show_recovery()
    elif cmd == "start":
        start()
    elif cmd == "health":
        health()
    elif cmd == "unlock-wallet":
        unlock()
    elif cmd == "set-node-login":
        from node_rpc import set_login
        value = json.load(sys.stdin)
        set_login(value["coin"], value["user"], value["password"])
    elif cmd == "check-servers":
        from electrum_settings import check_selection
        check_selection(json.load(sys.stdin))
    elif cmd == "rotate-web-password":
        rotate()
    else:
        raise RuntimeError("Unknown BasicSwap action.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        # Never disclose upstream responses or credentials in service logs.
        reason = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        print("BasicSwap: " + reason, file=sys.stderr)
        sys.exit(1)

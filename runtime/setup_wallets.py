"""Durable, one-time initialization for the private BasicSwap data volume."""
import json
import os
import secrets
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

from electrum_settings import COINS, configure_servers, local_server, selection

from basicswap.contrib.mnemonic import Mnemonic

ROOT = Path("/data/orderbook")
DATA = ROOT / "data"
CONFIG = DATA / "basicswap.json"
READY = ROOT / "initialized"
WEB_PASS = ROOT / "web-password"
WALLET_PASS = ROOT / "wallet-password"
PUBLIC_RELAYS = ["wss://relay.primal.net", "wss://nos.lol", "wss://nostr.mom"]
XMR_GENESIS = "418015bb9ae982a1975da7d79277c2705727a56894ba0fb246adaabb1f4632e3"
PYTHON = "/opt/venv/bin/python"


def atomic_file(path, value):
    temporary = path.with_name("." + path.name + "-" + secrets.token_hex(8))
    fd = os.open(temporary, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)


def read_password(path):
    return path.read_text(encoding="utf-8").strip()


def endpoint():
    choice = ROOT / "xmr-endpoint"
    url = choice.read_text().strip() if choice.exists() else "https://xmr.triplebit.org:443"
    parsed = urllib.parse.urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or parsed.path not in ("", "/")):
        raise RuntimeError("Enter an HTTPS Monero daemon origin without credentials or a path.")
    name = parsed.hostname
    host = "https://" + ("[" + name + "]" if ":" in name else name)
    return host, parsed.port or 443


def remote_rpc(host, port, method, params=None):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode()
    request = urllib.request.Request(f"{host}:{port}/json_rpc", data=body,
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)["result"]


def verified_height(host, port):
    info = remote_rpc(host, port, "get_info")
    if not all(info.get(key) is True for key in ("mainnet", "restricted", "synchronized")):
        raise RuntimeError("Monero RPC must be restricted, synced and on mainnet.")
    block = remote_rpc(host, port, "get_block_header_by_height", {"height": 0})
    if block["block_header"]["hash"] != XMR_GENESIS or int(info["height"]) < 2:
        raise RuntimeError("Monero mainnet genesis verification failed.")
    return int(info["height"])


def prepare_cmd(directory, *extra, input_data=None, env=None):
    cmd = [PYTHON, "-m", "basicswap.bin.prepare", "--mainnet", "--datadir=" + str(directory),
           "--bindir=/opt/coins", "--nocores", *extra]
    # Keep upstream preparation and any sensitive diagnostics outside host service logs.
    subprocess.run(cmd, input=input_data, env=env, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, check=True)


def initialize(host, port, height):
    intent = ROOT / "initializing"
    if DATA.exists() or DATA.is_symlink():
        # Exposure is possible only after all wallets and the Nostr identity exist.
        # Resume an interrupted final activation only for our own complete stage.
        if (intent.is_file() and DATA.is_symlink() and DATA.resolve().parent == ROOT
                and (DATA / ".wallets-prepared").is_file()):
            atomic_file(READY, "1\n")
            intent.unlink()
            return
        raise RuntimeError("Unrecognized existing data. Restore a complete backup; existing files preserved.")
    if not intent.exists():
        if any(p.exists() for p in (WEB_PASS, WALLET_PASS, ROOT / "recovery-phrase")):
            raise RuntimeError("Found existing credentials without wallet data. Restore a complete backup.")
        plan = dict(seed=Mnemonic("english").generate(256), web=secrets.token_urlsafe(24),
                    wallet=secrets.token_urlsafe(32), height=max(0, height - 12), time=int(time.time()) - 3600)
        atomic_file(intent, json.dumps(plan))
    plan = json.loads(intent.read_text())
    seed, web_password, wallet_password = plan["seed"], plan["web"], plan["wallet"]
    if not Mnemonic("english").check(seed) or not web_password or not wallet_password:
        raise RuntimeError("Invalid initialization record. Restore the service backup.")
    atomic_file(WEB_PASS, web_password + "\n")
    atomic_file(WALLET_PASS, wallet_password + "\n")
    atomic_file(ROOT / "recovery-phrase", seed + "\n")
    restore_height = int(plan["height"])
    atomic_file(ROOT / "xmr-restore-height", str(restore_height) + "\n")
    # Never overwrite a previous wallet. Retry private, pre-activation stages using
    # the original seed and birth height. No stage is published until complete.
    stage = ROOT / ("wallets-" + secrets.token_hex(8))
    stage.mkdir(mode=0o700)
    env = dict(os.environ, WALLET_ENCRYPTION_PWD=wallet_password, XMR_RPC_HOST=host,
               XMR_RPC_PORT=str(port), XMR_MANAGE_DAEMON="false", XMR_WALLET_MANAGE_DAEMON="true",
               DEFAULT_XMR_RESTORE_HEIGHT=str(restore_height), DEFAULT_RESTORE_TIME=str(plan["time"]),
               CHECK_FOR_BSX_UPDATES="false")
    prepare_cmd(stage, "--withcoins=bitcoin,bitcoinblake2b,monero,litecoin,ethereum,arc", "--ltc-mode=electrum",
                *[f"--{ticker}-electrum-server={local_server(package)}" for ticker, package in selection().items() if package not in ("public", "rpc")], "--btc-mode=electrum", "--xbt-mode=electrum",
                "--htmlhost=127.0.0.1", "--wshost=127.0.0.1", "--particl_mnemonic", "--client-auth-password",
                input_data=(seed + "\n" + web_password + "\n").encode(), env=env)
    prepare_cmd(stage, "--addnetwork=nostr", env=dict(os.environ, NOSTR_RELAYS=",".join(PUBLIC_RELAYS)))
    configure(host, port, stage / "basicswap.json", fresh=True)
    atomic_file(stage / ".wallets-prepared", "1\n")
    DATA.symlink_to(stage.name, target_is_directory=True)
    atomic_file(READY, "1\n")
    intent.unlink()


def add_draft_wallets():
    """Resume at the first missing coin after an interrupted private-package upgrade."""
    for coin in ("litecoin", "ethereum", "arc"):
        if coin in json.loads(CONFIG.read_text())["chainclients"]:
            continue
        args = ["--ltc-mode=electrum"] if coin == "litecoin" else []
        prepare_cmd(DATA, f"--addcoin={coin}", *args,
                    env=dict(os.environ, WALLET_ENCRYPTION_PWD=read_password(WALLET_PASS)))


def configure(host, port, path=CONFIG, fresh=False):
    config = json.loads(path.read_text())
    if not config.get("client_auth_hash"):
        raise RuntimeError("Native web password protection is required.")
    networks = [net for net in config["networks"] if net["type"] == "nostr"]
    if len(networks) != 1 or not networks[0].get("private_key"):
        raise RuntimeError("Missing Nostr identity. Restore a complete backup.")
    networks[0]["enabled"] = True
    config.setdefault("session_timeout_minutes", 1440)
    config.setdefault("secure_cookies", True)
    config.update(htmlhost="127.0.0.1", htmlport=12700, wshost="127.0.0.1", wsport=11700,
                  wsclientport=12701, networks=networks, check_updates=False)
    origin_file = ROOT / "allowed-origins"
    if origin_file.exists():
        origins = [line.strip() for line in origin_file.read_text().splitlines() if line.strip()]
        for origin in origins:
            parts = urllib.parse.urlsplit(origin)
            if (parts.scheme not in ("http", "https") or not parts.hostname or "*" in origin
                    or parts.path or parts.query or parts.fragment or parts.username or parts.password):
                raise RuntimeError("Invalid StartOS web origin.")
        config["allowed_hosts"] = origins
    selected = selection()
    if fresh:
        for ticker, package in selected.items():
            if package not in ("public", "rpc"):
                config["chainclients"][COINS[ticker]]["startos_public_electrum"] = {}
    configure_servers(config, selected)
    coins = config["chainclients"]
    from node_rpc import apply_node
    for ticker, backend in selected.items():
        wallet = coins[COINS[ticker]]
        if backend.startswith("fulcrum"):
            from electrum_settings import verify_index
            verify_index(ticker, backend)
        apply_node(ticker, wallet, backend)
        if wallet["connection_type"] not in ("electrum", "rpc") or wallet["manage_daemon"]:
            raise RuntimeError("Select a supported external wallet backend.")
    if coins["particl"]["bindir"] != "/opt/coins/particl" or not coins["particl"]["manage_daemon"]:
        raise RuntimeError("The internal Particl wallet must use the offline launcher.")
    coins["monero"].update(manage_daemon=False, manage_wallet_daemon=True, trusted_daemon=False,
                           rpchost=host, rpcport=port)
    wallet_config = path.parent / "monero" / "monero_wallet.conf"
    managed = ("daemon-ssl=", "daemon-ssl-ca-certificates=", "daemon-ssl-allow-any-cert=")
    lines = [line for line in wallet_config.read_text().splitlines() if not line.startswith(managed)]
    atomic_file(wallet_config, "\n".join(lines) + "\n")
    atomic_file(path, json.dumps(config, indent=2) + "\n")

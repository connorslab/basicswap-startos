"""Select StartOS wallet servers without moving keys or changing the wallet mode."""
import json
from pathlib import Path

DEFAULTS = {"btc": "fulcrum", "xbt": "electrs-pruned"}
CHOICES = {"btc": {"fulcrum", "fulcrum-pruned", "electrs", "public", "rpc"},
           "xbt": {"fulcrum", "fulcrum-pruned", "electrs-pruned", "public", "rpc"}}
COINS = {"btc": "bitcoin", "xbt": "bitcoinblake2b"}
SERVER_KEYS = ("electrum_clearnet_servers", "electrum_onion_servers", "max_electrum_servers")


def selection(path=Path("/data/electrum.json")):
    try:
        value = json.loads(path.read_text())
    except FileNotFoundError:
        return DEFAULTS.copy()
    if not isinstance(value, dict) or any(value.get(k) not in allowed for k, allowed in CHOICES.items()):
        raise ValueError("Invalid BTC or XBT wallet server selection")
    return value


def local_server(package):
    return f"{package}.startos:50001:t"


def configure_servers(config, selected):
    for ticker, package in selected.items():
        wallet = config["chainclients"][COINS[ticker]]
        if package == "rpc":
            continue  # Retain the current Electrum server until the native mode switch.
        saved = "startos_public_electrum"
        if package == "public":
            if saved in wallet:
                for key in SERVER_KEYS:
                    wallet.pop(key, None)
                wallet.update(wallet.pop(saved))
            continue
        if config.get("use_tor"):
            raise ValueError("Local StartOS indexers require a direct connection")
        if saved not in wallet:
            wallet[saved] = {k: wallet[k] for k in SERVER_KEYS if k in wallet}
        wallet.update(electrum_clearnet_servers=[local_server(package)],
                      electrum_onion_servers=[], max_electrum_servers=1)


def verify_index(coin, package):
    import hashlib
    import socket
    from basicswap.interface.xbt.headers import XBTHeaderNet
    from node_rpc import FORK_HEIGHT, NODES

    # The chains share their genesis. Verify a header after divergence.
    with socket.create_connection((package + ".startos", 50001), timeout=5) as conn:
        with conn.makefile("rb") as stream:
            def call(method, params, request_id):
                request = {"id": request_id, "method": method, "params": params}
                conn.sendall(json.dumps(request).encode() + b"\n")
                reply = json.loads(stream.readline(8192))
                if reply.get("id") != request_id or reply.get("error"):
                    raise ValueError("Local Electrum server did not return the requested header")
                return reply["result"]

            call("server.version", ["BasicSwap", ["1.4", "1.8" if coin == "xbt" else "1.4.3"]], 1)
            raw = bytes.fromhex(call("blockchain.block.header", [FORK_HEIGHT], 2))
    if coin == "xbt":
        XBTHeaderNet("mainnet").decode_header(raw, FORK_HEIGHT)
    elif len(raw) != 80 or hashlib.sha256(hashlib.sha256(raw).digest()).digest()[::-1].hex() != NODES["btc"][2]:
        raise ValueError("Wrong Bitcoin checkpoint on local Electrum server")


def check_selection(selected):
    from node_rpc import NodeRPC
    from setup_wallets import CONFIG, ROOT
    if set(selected) != set(CHOICES) or any(selected[k] not in CHOICES[k] for k in CHOICES):
        raise ValueError("Invalid server selection")
    config = json.loads(CONFIG.read_text())["chainclients"] if CONFIG.exists() else {}
    for ticker, backend in selected.items():
        if backend == "rpc":
            login = json.loads((ROOT / f"{ticker}-node-login").read_text())
            NodeRPC(ticker, login).verify()
        elif config.get(COINS[ticker], {}).get("connection_type") == "rpc":
            raise RuntimeError("Switch to Light Wallet in BasicSwap first.")
        elif backend != "public":
            verify_index(ticker, backend)

"""Recover implicit server choices once during a StartOS package upgrade."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from electrum_settings import COINS, LOCAL_INDEXERS, local_server, validate_selection


def preserve(volume):
    target = volume / "electrum.json"
    if target.exists():
        validate_selection(json.loads(target.read_text()))
        return
    config = volume / "orderbook/data/basicswap.json"
    if not config.exists():
        return
    wallets = json.loads(config.read_text())["chainclients"]
    servers = {local_server(name): name for name in LOCAL_INDEXERS}
    selected = {}
    for coin, name in COINS.items():
        wallet = wallets.get(name, {})
        endpoints = wallet.get("electrum_clearnet_servers", [])
        if wallet.get("connection_type") == "rpc" or wallet.get("startos_rpc_ready"):
            selected[coin] = "rpc"
        elif len(endpoints) == 1 and endpoints[0] in servers:
            selected[coin] = servers[endpoints[0]]
        elif "startos_public_electrum" in wallet:
            raise ValueError("Ambiguous local Electrum configuration. Review the saved wallet servers.")
        else:
            selected[coin] = "public"  # Retains custom server lists in basicswap.json.
    validate_selection(selected)
    with NamedTemporaryFile(mode="w", dir=volume) as out:
        json.dump(selected, out)
        out.flush()
        os.fchmod(out.fileno(), 0o644)
        os.fsync(out.fileno())
        os.link(out.name, target)


if __name__ == "__main__":
    preserve(Path("/data"))

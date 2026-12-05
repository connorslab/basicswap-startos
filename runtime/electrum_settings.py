"""Select StartOS wallet servers without moving keys or changing the wallet mode."""
import json
from pathlib import Path

DEFAULTS = {"btc": "fulcrum", "xbt": "electrs-pruned"}
CHOICES = {"btc": {"fulcrum", "electrs", "public"}, "xbt": {"electrs-pruned", "public"}}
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

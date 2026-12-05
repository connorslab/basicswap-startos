"""StartOS node RPC access. Each chain uses its own node and named wallets."""
import base64
import hashlib
import http.client
import json
from pathlib import Path

from basicswap.interface.xbt.chainparams import FORK_HEIGHT, XBT_FORK_HASH

NODES = {
    "btc": ("bitcoind.startos", 8332, "00000000000000000001d82da6ecccf08e07afa383f9212b0e1b95cc72430c00"),
    "xbt": ("knots-blake2b.startos", 18443, XBT_FORK_HASH),
}
ROOT = Path("/data/orderbook")
RPC_FIELDS = ("rpcauth", "rpcuser", "rpcpassword", "rpchost", "rpcport",
              "wallet_name", "watch_wallet_name", "use_descriptors")


class NodeRPC:
    def __init__(self, coin, login):
        self.host, self.port, self.checkpoint = NODES[coin]
        self.login = login

    def call(self, method, params=None, wallet=None):
        # A fixed local destination, no proxies or redirects. Never emit credentials or request bodies.
        connection = http.client.HTTPConnection(self.host, self.port, timeout=12)
        auth = base64.b64encode(f"{self.login['user']}:{self.login['password']}".encode()).decode()
        try:
            connection.request("POST", "/wallet/" + wallet if wallet else "/",
                               json.dumps({"jsonrpc": "1.0", "id": 1, "method": method, "params": params or []}),
                               {"Authorization": "Basic " + auth, "Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                raise RuntimeError(f"Local node rejected {method} (HTTP {response.status}).")
            reply = json.load(response)
            if reply.get("error") or "result" not in reply:
                raise RuntimeError(f"Local node rejected {method}.")
            return reply["result"]
        finally:
            connection.close()

    def verify(self):
        if self.call("getblockhash", [FORK_HEIGHT]) != self.checkpoint:
            raise RuntimeError("The selected node is on the wrong chain.")
        self.call("listwalletdir")

    def prepare_wallets(self, name, password):
        existing = {item["name"] for item in self.call("listwalletdir")["wallets"]}
        loaded = self.call("listwallets")
        for wallet, watch in ((name, False), (name + "-watch", True)):
            if wallet not in existing:
                self.call("createwallet", [wallet, watch, True, "" if watch else password, False, True])
            elif wallet not in loaded:
                self.call("loadwallet", [wallet])
            info = self.call("getwalletinfo", wallet=wallet)
            if (info.get("walletname") != wallet or not info.get("descriptors")
                    or info.get("private_keys_enabled") != (not watch)
                    or (not watch and "unlocked_until" not in info)):
                raise RuntimeError("The named BasicSwap node wallet has incompatible settings.")


def set_login(coin, user, password):
    from setup_wallets import atomic_file
    if (coin not in NODES or not user or not password or ":" in user
            or any(c in user + password for c in "/?#[]\t\r\n\x00")):
        raise ValueError("Invalid node RPC login")
    login = {"user": user, "password": password}
    NodeRPC(coin, login).verify()
    atomic_file(ROOT / f"{coin}-node-login", json.dumps(login))


def apply_node(coin, wallet, selected, root=ROOT):
    mode = wallet.get("connection_type")
    if selected != "rpc":
        if mode == "rpc":
            raise RuntimeError("Switch back to Light Wallet in BasicSwap before changing the wallet server.")
        if wallet.pop("startos_rpc_ready", False):
            for key in RPC_FIELDS:
                wallet.pop(key, None)
            wallet.update(wallet.pop("startos_previous_node_settings", {}))
        return
    login = json.loads((root / f"{coin}-node-login").read_text())
    node = NodeRPC(coin, login)
    node.verify()
    # Install-specific name also survives restoration from the original recovery words.
    identity = hashlib.sha256((root / "recovery-phrase").read_bytes().strip()).hexdigest()[:20]
    name = f"basicswap-{coin}-{identity}"
    if mode == "rpc":
        node.prepare_wallets(name, (root / "wallet-password").read_text().strip())
    if not wallet.get("startos_rpc_ready"):
        wallet["startos_previous_node_settings"] = {k: wallet[k] for k in RPC_FIELDS if k in wallet}
    wallet.pop("rpcauth", None)
    wallet.update(startos_rpc_ready=True, manage_daemon=False, rpchost=node.host, rpcport=node.port,
                  rpcuser=login["user"], rpcpassword=login["password"], wallet_name=name,
                  watch_wallet_name=name + "-watch", use_descriptors=True)

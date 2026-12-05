import unittest
from runtime.electrum_settings import DEFAULTS, configure_servers


class WalletServersTest(unittest.TestCase):
    def test_defaults_are_local_and_selections_are_independent(self):
        btc = {"electrum_clearnet_servers": ["btc.example:50002:s"]}
        config = {"chainclients": {"bitcoin": btc, "bitcoinblake2b": {}}}
        configure_servers(config, DEFAULTS)
        configure_servers(config, DEFAULTS)
        self.assertEqual(btc["electrum_clearnet_servers"], ["fulcrum.startos:50001:t"])
        xbt = config["chainclients"]["bitcoinblake2b"]
        self.assertEqual(xbt["electrum_clearnet_servers"], ["electrs-pruned.startos:50001:t"])
        self.assertEqual(xbt["max_electrum_servers"], 1)
        configure_servers(config, dict(DEFAULTS, btc="public"))
        self.assertEqual(btc, {"electrum_clearnet_servers": ["btc.example:50002:s"]})
        self.assertEqual(xbt["electrum_clearnet_servers"], ["electrs-pruned.startos:50001:t"])
        configure_servers(config, {"btc": "public", "xbt": "public"})
        self.assertEqual(xbt, {})

    def test_fulcrum_for_each_coin(self):
        for ticker, name in (("btc", "bitcoin"), ("xbt", "bitcoinblake2b")):
            for package in ("fulcrum", "fulcrum-pruned"):
                config = {"chainclients": {name: {"connection_type": "electrum"}}}
                configure_servers(config, {ticker: package})
                self.assertEqual(config["chainclients"][name]["electrum_clearnet_servers"],
                                 [package + ".startos:50001:t"])

    def test_rpc_staging_preserves_electrum(self):
        from copy import deepcopy
        wallet = {"connection_type": "electrum", "electrum_clearnet_servers": ["local:50001:t"]}
        config = {"chainclients": {"bitcoinblake2b": deepcopy(wallet)}}
        configure_servers(config, {"xbt": "rpc"})
        self.assertEqual(config["chainclients"]["bitcoinblake2b"], wallet)

    def test_wrong_chain_never_touches_wallets(self):
        from unittest.mock import patch
        from node_rpc import NodeRPC
        node = NodeRPC("xbt", {"user": "unused", "password": "unused"})
        with patch.object(node, "call", return_value="wrong") as call:
            with self.assertRaisesRegex(RuntimeError, "wrong chain"):
                node.verify()
        self.assertEqual(call.call_count, 1)

    def test_leaving_rpc_requires_native_migration(self):
        from node_rpc import apply_node
        with self.assertRaisesRegex(RuntimeError, "Light Wallet"):
            apply_node("btc", {"connection_type": "rpc"}, "public")

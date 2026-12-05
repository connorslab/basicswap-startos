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

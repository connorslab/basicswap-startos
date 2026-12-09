import unittest
from runtime.electrum_settings import DEFAULTS, configure_servers


class WalletServersTest(unittest.TestCase):
    def test_public_defaults_and_independent_local_selections(self):
        btc = {"electrum_clearnet_servers": ["btc.example:50002:s"]}
        config = {"chainclients": {"bitcoin": btc, "bitcoinblake2b": {}}}
        self.assertEqual(DEFAULTS, {"btc": "public", "xbt": "public"})
        configure_servers(config, DEFAULTS)
        self.assertEqual(btc["electrum_clearnet_servers"], ["btc.example:50002:s"])
        local = {"btc": "fulcrum", "xbt": "electrs-pruned"}
        configure_servers(config, local)
        configure_servers(config, local)
        self.assertEqual(btc["electrum_clearnet_servers"], ["fulcrum.startos:50001:t"])
        xbt = config["chainclients"]["bitcoinblake2b"]
        self.assertEqual(xbt["electrum_clearnet_servers"], ["electrs-pruned.startos:50001:t"])
        self.assertEqual(xbt["max_electrum_servers"], 1)
        configure_servers(config, dict(local, btc="public"))
        self.assertEqual(btc, {"electrum_clearnet_servers": ["btc.example:50002:s"]})
        self.assertEqual(xbt["electrum_clearnet_servers"], ["electrs-pruned.startos:50001:t"])
        configure_servers(config, {"btc": "public", "xbt": "public"})
        self.assertEqual(xbt, {})

    def test_upgrade_keeps_active_and_explicit_connections(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from preserve_wallet_servers import preserve

        with TemporaryDirectory() as temp:
            volume = Path(temp)
            config = volume / "orderbook/data/basicswap.json"
            config.parent.mkdir(parents=True)
            target = volume / "electrum.json"
            preserve(volume)
            self.assertFalse(target.exists())
            for wallet, expected in [
                ({}, "public"),
                ({"electrum_clearnet_servers": ["custom:50002:s"]}, "public"),
                ({"connection_type": "rpc"}, "rpc"),
                ({"startos_rpc_ready": True}, "rpc"),
                ({"electrum_clearnet_servers": ["electrs-pruned.startos:50001:t"]}, "electrs-pruned"),
            ]:
                original = json.dumps({"chainclients": {"bitcoin": wallet, "bitcoinblake2b": {}}})
                config.write_text(original)
                preserve(volume)
                self.assertEqual(json.loads(target.read_text()), {"btc": expected, "xbt": "public"})
                target.unlink()
                self.assertEqual(config.read_text(), original)
            saved = '{"btc":"rpc", "xbt":"fulcrum-pruned"}'
            target.write_text(saved)
            preserve(volume)
            self.assertEqual(target.read_text(), saved)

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

    def test_all_server_pairs(self):
        from itertools import product
        from runtime.electrum_settings import LOCAL_INDEXERS, SERVERS, validate_selection

        for btc, xbt in product(SERVERS, repeat=2):
            with self.subTest(btc=btc, xbt=xbt):
                selected = {"btc": btc, "xbt": xbt}
                if btc == xbt and btc in LOCAL_INDEXERS:
                    with self.assertRaisesRegex(ValueError, "one chain"):
                        validate_selection(selected)
                else:
                    validate_selection(selected)

    def test_local_checkpoint_at_save_and_startup(self):
        from basicswap.interface.electrum_blockchain import InvalidHeader
        import io
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import MagicMock, patch
        from electrum_settings import check_selection
        from setup_wallets import configure

        headers = {
            "btc": (
                "00c0cd2f5020e5d6a59cf5acc8ab25e86ded4c3528c5216205ca01000000000000000000"
                "317c696ea6df187e55b05be2146a5afffa3d3f7d9c23c8cec147d52d9f8b3e0ea6a6776a3d35021742202ecb"
            ),
            "xbt": (
                "000000a0657e02138733654183a2c7320d85ca9d743fe139c4bb010000000000"
                "00000000c137a8515a0f6b3aaf6049cc7611787c022ad523d51094be0a0363d0"
                "dc0bc7684dca936a4f8d001a5671798c84daeb494dca936a00000000b1ccf00d"
                "0300000000000000000000001e03000000000000000000000000000000000000"
                "68ac0e0000000000000000000000000000000000000000000000000000000000"
                "00000000"
            ),
        }
        selected = {"btc": "electrs-pruned", "xbt": "fulcrum"}
        chains = {"electrs-pruned.startos": "btc", "fulcrum.startos": "xbt"}

        def connect(address, timeout):
            host, port = address
            self.assertEqual(port, 50001)
            replies = [("server.version", ["test", "1.4"]),
                       ("blockchain.block.header", headers[chains[host]])]
            stream = io.BytesIO()
            sock = MagicMock()
            sock.__enter__.return_value = sock
            sock.makefile.return_value = stream

            def respond(line):
                request = json.loads(line)
                method, result = replies.pop(0)
                self.assertEqual(request["method"], method)
                if method == "blockchain.block.header":
                    self.assertEqual(request["params"], [961640])
                offset = stream.tell()
                stream.write(json.dumps({"id": request["id"], "result": result}).encode() + b"\n")
                stream.seek(offset)
            sock.sendall.side_effect = respond
            return sock

        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "basicswap.json"
            wallet = {"connection_type": "electrum", "manage_daemon": False}
            wallets = {"bitcoin": wallet.copy(), "bitcoinblake2b": wallet.copy(),
                       "particl": {"bindir": "/opt/coins/particl", "manage_daemon": True},
                       "monero": {}}
            configure_servers({"chainclients": wallets}, DEFAULTS)
            path.write_text(json.dumps({"chainclients": wallets, "client_auth_hash": "fixture",
                                        "networks": [{"type": "nostr", "private_key": "fixture"}]}))
            (root / "monero").mkdir()
            conf = root / "monero/monero_wallet.conf"
            conf.write_text("log-level=0\n")
            with patch("socket.create_connection", side_effect=connect), patch(
                    "setup_wallets.CONFIG", path), patch("setup_wallets.selection", return_value=selected):
                check_selection(selected)
                configure("localhost", 18081, path)
                saved = path.read_bytes()
                coins = json.loads(saved)["chainclients"]
                for coin, server in (("bitcoin", "electrs-pruned"), ("bitcoinblake2b", "fulcrum")):
                    self.assertEqual(coins[coin]["electrum_clearnet_servers"], [server + ".startos:50001:t"])
                for host, wrong in (("fulcrum.startos", "btc"), ("electrs-pruned.startos", "xbt")):
                    with self.subTest(host=host), patch.dict(chains, {host: wrong}):
                        for attempt in (lambda: check_selection(selected), lambda: configure("localhost", 18081, path)):
                            with self.assertRaises((ValueError, InvalidHeader)):
                                attempt()
                            self.assertEqual(path.read_bytes(), saved)

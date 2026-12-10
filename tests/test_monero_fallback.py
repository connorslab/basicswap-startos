import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import setup_wallets as wallets


class TestInitialEndpoint(unittest.TestCase):
    primary = ("https://us.node.monero.one", 443)
    fallback = ("https://node.sethforprivacy.com", 443)

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for name, value in (("ROOT", self.root), ("DATA", self.root / "data"),
                            ("READY", self.root / "initialized")):
            self.enterContext(patch.object(wallets, name, value))
        self.enterContext(patch.dict(os.environ, BSX_XMR_URL=""))
        self.check = self.enterContext(patch.object(wallets, "verified_height"))
        self.choice = self.root / "xmr-endpoint"

    def test_healthy_primary(self):
        self.check.return_value = 100
        self.assertEqual(wallets.initial_monero_endpoint(*self.primary), (*self.primary, 100))
        self.assertFalse(self.choice.exists())

    def test_verified_fallback_is_saved_and_reused(self):
        self.check.side_effect = [RuntimeError("unsynced"), 101]
        self.assertEqual(wallets.initial_monero_endpoint(*self.primary), (*self.fallback, 101))
        self.assertEqual(wallets.endpoint(), self.fallback)
        self.assertEqual([call.args for call in self.check.call_args_list], [self.primary, self.fallback])

    def test_unverified_fallback_is_never_saved(self):
        self.check.side_effect = [OSError("timeout"), RuntimeError("genesis")]
        with self.assertRaisesRegex(RuntimeError, "genesis"):
            wallets.initial_monero_endpoint(*self.primary)
        self.assertFalse(self.choice.exists())

    def test_explicit_endpoints_and_existing_wallets_never_switch(self):
        self.check.side_effect = OSError("offline")
        for marker in ("xmr-endpoint", "data", "initializing", "initialized", "environment"):
            with self.subTest(marker=marker):
                if marker == "environment":
                    os.environ["BSX_XMR_URL"] = self.primary[0]
                else:
                    (self.root / marker).touch()
                self.check.reset_mock()
                with self.assertRaises(OSError):
                    wallets.initial_monero_endpoint(*self.primary)
                self.check.assert_called_once_with(*self.primary)
                if marker != "environment":
                    (self.root / marker).unlink()

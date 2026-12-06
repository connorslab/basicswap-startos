import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

from basicswap.basicswap import BasicSwap
from basicswap.chainparams import Coins, chainparams
from basicswap.db import create_db
from xbt_upgrade import migrate


class TestXbtUpgrade(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name, "db.sqlite")
        create_db(str(self.path), None)
        self.old = 87  # Synthetic prior wallet index.
        self.config = self.path.with_name("basicswap.json")
        self.original = json.dumps({"chainclients": {"bitcoinblake2b": {"coin_id": self.old, "keep": True}}})
        self.config.write_text(self.original)
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO wallets (coin_id,balance_type,wallet_data) VALUES (?,0,json_object('name',?))",
                       (self.old, chainparams[Coins.XBT]["display_name"]))
            db.execute("INSERT INTO wallet_state (coin_type,last_external_index) VALUES (?,12)", (self.old,))
            db.execute("INSERT INTO offers (coin_from,coin_to,offer_id,was_sent) VALUES (?,?,?,0)",
                       (self.old, int(Coins.XMR), b"untrusted"))
            db.execute("INSERT INTO offers (coin_from,coin_to,offer_id,was_sent,expire_at) VALUES (?,?,?,1,0)",
                       (int(Coins.BTC), self.old, b"ours"))

    def test_migrate_once(self):
        for _ in range(2):
            migrate(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT coin_type,last_external_index FROM wallet_state").fetchall(),
                             [(int(Coins.XBT), 12)])
            self.assertEqual(db.execute("SELECT offer_id,coin_to,active_ind FROM offers").fetchall(),
                             [(b"ours", int(Coins.XBT), 0)])
            index, = db.execute("SELECT value FROM kv_int WHERE key='paperclip_xbt_wallet_key_index'").fetchone()
        self.assertEqual(json.loads(self.config.read_text())["chainclients"]["bitcoinblake2b"],
                         {"coin_id": int(Coins.XBT), "keep": True})
        self.assertEqual(self.config.with_name("before-xbt-id-basicswap.json").read_text(), self.original)
        self.config.write_text(self.original)
        migrate(self.path)
        self.assertEqual(json.loads(self.config.read_text())["chainclients"]["bitcoinblake2b"]["coin_id"], int(Coins.XBT))
        client = Mock(_xbt_wallet_key_index=index)
        BasicSwap.getWalletKey(client, Coins.XBT, 1)
        client.getWalletKeyAtPath.assert_called_once_with(f"44445555h/1h/{self.old}/1")
        backup, = self.path.parent.glob("before-xbt-id-*.sqlite")
        with sqlite3.connect(backup) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM offers").fetchone(), (2,))

    def test_open_offer(self):
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE offers SET active_ind=1,expire_at=? WHERE was_sent=1", (int(time.time())+7200,))
        with self.assertRaisesRegex(RuntimeError, "open XBT offers"):
            migrate(self.path)

    def test_pending_bid(self):
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO bids (offer_id,bid_id,in_progress) VALUES (?,?,1)", (b"untrusted", b"bid"))
        with self.assertRaisesRegex(RuntimeError, "pending XBT bids"):
            migrate(self.path)
        self.assertFalse(list(self.path.parent.glob("before-xbt-id-*")))

    def test_conflicting_state_rolls_back(self):
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO addresspool (coin_type) VALUES (?)", (int(Coins.XBT),))
        with self.assertRaisesRegex(RuntimeError, "Conflicting records"):
            migrate(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT coin_type FROM wallet_state").fetchone(), (self.old,))

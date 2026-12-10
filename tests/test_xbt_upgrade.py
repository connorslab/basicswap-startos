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
from basicswap.basicswap_util import BidStates
from xbt_upgrade import migrate


class TestXbtUpgrade(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name, "db.sqlite")
        create_db(str(self.path), None)
        self.old = 23
        self.config = self.path.with_name("basicswap.json")
        self.original = json.dumps({"chainclients": {"bitcoinblake2b": {"coin_id": self.old, "keep": True}}})
        self.config.write_text(self.original)
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO wallets (coin_id,balance_type,wallet_data) VALUES (?,0,json_object('name',?))",
                       (self.old, chainparams[Coins.BTCB2]["display_name"]))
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
                             [(int(Coins.BTCB2), 12)])
            self.assertEqual(db.execute("SELECT offer_id,coin_to,active_ind FROM offers").fetchall(),
                             [(b"ours", int(Coins.BTCB2), 0)])
            index, = db.execute("SELECT value FROM kv_int WHERE key='paperclip_xbt_wallet_key_index'").fetchone()
        self.assertEqual(json.loads(self.config.read_text())["chainclients"]["bitcoinblake2b"],
                         {"coin_id": int(Coins.BTCB2), "keep": True})
        self.assertEqual(self.config.with_name("before-xbt-23-to-22-basicswap.json").read_text(), self.original)
        self.config.write_text(self.original)
        migrate(self.path)
        self.assertEqual(json.loads(self.config.read_text())["chainclients"]["bitcoinblake2b"]["coin_id"], int(Coins.BTCB2))
        client = Mock(_xbt_wallet_key_index=index)
        BasicSwap.getWalletKey(client, Coins.BTCB2, 1)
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

    def add_failed_bid(self, state, in_progress):
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO bidstates(state_id,swap_ended,swap_failed,in_progress,in_error) "
                       "VALUES (?,0,1,0,0)", (state,))
            db.execute("INSERT INTO bids(offer_id,bid_id,state,in_progress) VALUES(?,?,?,?)",
                       (b"ours", state.name.encode(), state, in_progress))

    def test_settled_refund_and_swipe_remain_history(self):
        states = (BidStates.XMR_SWAP_FAILED_REFUNDED, BidStates.XMR_SWAP_FAILED_SWIPED)
        for state in states:
            self.add_failed_bid(state, 0)
        migrate(self.path)
        migrate(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(set(db.execute("SELECT state,in_progress FROM bids")), {(s, 0) for s in states})
            self.assertEqual(db.execute("SELECT value FROM kv_int WHERE key='paperclip_xbt_wallet_key_index'").fetchone(), (23,))

    def test_unconfirmed_recovery_still_blocks(self):
        self.add_failed_bid(BidStates.XMR_SWAP_NOSCRIPT_TX_RECOVERED, 0)
        with self.assertRaisesRegex(RuntimeError, "pending XBT bids"):
            migrate(self.path)

    def test_refund_requires_deactivation_and_no_outstanding_work(self):
        state = BidStates.XMR_SWAP_FAILED_REFUNDED
        self.add_failed_bid(state, 1)
        with self.assertRaisesRegex(RuntimeError, "pending XBT bids"):
            migrate(self.path)
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE bids SET in_progress=0")
        for table, columns, values in (
            ("actions", "linked_id,active_ind", "?,1"),
            ("wallet_locked_utxos", "bid_id", "?"),
            ("wallet_pending_txs", "bid_id", "?"),
        ):
            with self.subTest(table=table), sqlite3.connect(self.path) as db:
                db.execute(f"INSERT INTO {table}({columns}) VALUES({values})", (state.name.encode(),))
                db.commit()
                with self.assertRaisesRegex(RuntimeError, "pending XBT bids"):
                    migrate(self.path)
                db.execute(f"DELETE FROM {table}")
        self.assertEqual(self.config.read_text(), self.original)

    def test_expired_unfunded_bids_migrate_with_history(self):
        expired = int(BidStates.BID_EXPIRED)
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO bidstates(state_id,swap_ended) VALUES (?,1)", (expired,))
            for state in (BidStates.BID_SENT, BidStates.BID_RECEIVED):
                db.execute("INSERT INTO bids(offer_id,bid_id,state,expire_at) VALUES(?,?,?,1)",
                           (b"ours", state.name.encode(), int(state)))
        migrate(self.path)
        migrate(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT state,active_ind FROM bids").fetchall(), [(expired,0)] * 2)
        with sqlite3.connect(next(self.path.parent.glob("before-xbt-id-*.sqlite"))) as backup:
            self.assertEqual({row[0] for row in backup.execute("SELECT state FROM bids")},
                             {BidStates.BID_SENT, BidStates.BID_RECEIVED})

    def test_unexpired_accepted_and_reserved_bids_block(self):
        with sqlite3.connect(self.path) as db:
            db.executemany("INSERT INTO bids(offer_id,bid_id,state,expire_at) VALUES(?,?,?,?)", [
                (b"ours", b"live", BidStates.BID_SENT, int(time.time())+3600),
                (b"ours", b"accepted", BidStates.BID_ACCEPTED, 1),
                (b"ours", b"reserved", BidStates.BID_RECEIVED, 1),
                (b"ours", b"otherwise-safe", BidStates.BID_RECEIVED, 1)])
            db.execute("INSERT INTO wallet_locked_utxos(bid_id) VALUES(?)", (b"reserved",))
            db.execute("INSERT INTO bidstates(state_id,swap_ended) VALUES (?,1)", (BidStates.BID_EXPIRED,))
        with self.assertRaisesRegex(RuntimeError, r"BID_SENT \(1\), BID_RECEIVED \(1\), BID_ACCEPTED \(1\)"):
            migrate(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT state FROM bids WHERE bid_id=?", (b"otherwise-safe",)).fetchone(),
                             (BidStates.BID_RECEIVED,))

    def test_conflicting_state_rolls_back(self):
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO addresspool (coin_type) VALUES (?)", (int(Coins.BTCB2),))
        with self.assertRaisesRegex(RuntimeError, "Conflicting XBT wallet"):
            migrate(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT coin_type FROM wallet_state").fetchone(), (self.old,))

    def test_previously_migrated_wallet_keeps_slot_22_after_interruption(self):
        with sqlite3.connect(self.path) as db:
            db.executemany("INSERT INTO kv_int(key,value) VALUES(?,?)", [
                ("paperclip_xbt_wire_id", 23), ("paperclip_xbt_wallet_key_index", 22)])
        migrate(self.path)
        self.config.write_text(self.original)
        migrate(self.path)
        with sqlite3.connect(self.path) as db:
            markers = dict(db.execute("SELECT key,value FROM kv_int"))
            self.assertEqual(markers["paperclip_xbt_wallet_key_index"], 22)
            self.assertEqual(markers["paperclip_xbt_wire_id"], 22)
        self.assertEqual(len(list(self.path.parent.glob("before-xbt-id-*.sqlite"))), 1)

    def test_native_22(self):
        with sqlite3.connect(self.path) as db:
            db.execute("DELETE FROM offers")
            db.execute("UPDATE wallet_state SET coin_type=22")
            db.execute("UPDATE wallets SET coin_id=22")
        self.config.write_text(self.original.replace('"coin_id": 23','"coin_id": 22'))
        migrate(self.path)
        migrate(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT last_external_index FROM wallet_state WHERE coin_type=22").fetchone(), (12,))

    def test_expired_handshake_with_funding_blocks(self):
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO bids(offer_id,bid_id,state,expire_at) VALUES(?,?,?,0)",
                       (b"ours", b"bid", int(BidStates.CONNECT_REQ_SENT)))
            db.execute("INSERT INTO transactions(bid_id) VALUES(?)", (b"bid",))
        with self.assertRaisesRegex(RuntimeError, "pending XBT bids"):
            migrate(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT state FROM bids").fetchone(), (int(BidStates.CONNECT_REQ_SENT),))

import hashlib
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from coincurve import PublicKey
from basicswap.db import create_db
from basicswap.interface.evm.swapfactory import SwapFactory
from basicswap.interface.evm.keys import commitment
from xbt_upgrade import migrate
from arc_refund import (
    BidStates, Coins, Concepts, EventLogTypes, Hold, SwapTypes,
    hash160, load_existing_wallets, pack_state, reconcile,
)


class RefundCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name, "db.sqlite")
        create_db(str(self.path), None)
        now = int(time.time())
        claim, refund = (n.to_bytes(32, "big") for n in (101, 202))
        a, b = [PublicKey.from_secret(k).format() for k in (claim, refund)]
        address = "0x" + "12" * 20
        self.script = "0014" + hash160(PublicKey.combine_keys([PublicKey(a), PublicKey(b)]).format()).hex()
        self.bid = b"test bid"
        self.arc = Mock()
        self.contract = Mock(wraps=SwapFactory(Mock(), address))
        self.arc.getContract.return_value = self.contract
        self.arc.usesContract.return_value = True
        self.arc.toWei.side_effect = lambda n: n * 10**10
        self.arc.rpc.get_block.return_value = {"number": 10}
        self.arc.rpc.get_receipt.return_value = {"status": 1, "transactionHash": b"lock", "blockNumber": 9}
        # Use the real contract encoding for the independently constructed receipt ID.
        actual = SwapFactory(Mock(), address)
        saved = actual.make_swap(address, address, commitment(a), commitment(b), 1, 2, 3,
                                 500 * 10**10, int.from_bytes(self.bid, "big"))
        self.contract.lock_swap_id.return_value = actual.swap_id(saved)
        self.contract.stage.return_value = "COMPLETED"
        self.contract.call.return_value = refund
        self.claim = claim
        self.block_tx = {"vout": [{"scriptPubKey": {"hex": "00"}}]}
        self.pool = []
        self.node = Mock()
        def rpc(method, params=None):
            if method == "getblockchaininfo":
                return {"chain": "main", "bestblockhash": "2", "blocks": 2, "headers": 2,
                        "initialblockdownload": False}
            if method == "getblockheader":
                return {"time": now, "mediantime": now - 9000}
            if method == "getblockhash":
                return str(params[0])
            if method == "getblock":
                return {"hash": "2", "previousblockhash": "1", "height": 2, "nTx": 1, "tx": [self.block_tx]}
            if method == "getrawmempool":
                return {"txids": self.pool, "mempool_sequence": 14}
            if method == "getrawtransaction":
                return {"vout": [{"scriptPubKey": {"hex": self.script}}]}
            if method == "getbestblockhash":
                return "2"
            raise AssertionError(method)
        self.node.call.side_effect = rpc
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO offers(offer_id,coin_from,coin_to,was_sent,swap_type) VALUES(?,23,?,1,?)",
                       (b"offer", Coins.ARC, SwapTypes.EVM_XMR_SWAP))
            db.execute("""INSERT INTO bids(bid_id,offer_id,state,states,created_at,chain_b_height_start,
                       was_received,amount_to) VALUES(?,?,?,?,?,2,1,500)""",
                       (self.bid, b"offer", BidStates.BID_ERROR,
                        pack_state(BidStates.XMR_SWAP_SCRIPT_COIN_LOCKED, now) + pack_state(BidStates.BID_ERROR, now), now))
            db.execute("""INSERT INTO evm_xmr_swaps(bid_id,evm_coin,contract_address,evm_addr,xmr_side_addr,
                       xmr_pkas,evm_pkas,xmr_pkbs,evm_pkbs,timeout1,timeout2,timeout3,evm_lock_tx_id)
                       VALUES(?,?,?,?,?,?,?,?,?,1,2,3,?)""", (self.bid, Coins.ARC, address, address, address, a,b,a,b,b"lock"))
            db.execute("INSERT INTO eventlog(linked_type,linked_id,event_type,event_msg) VALUES(?,?,?,?)",
                       (Concepts.BID,self.bid,EventLogTypes.ERROR,"checkQueuedActions failed: RPC error {'code': -18}"))

    def assert_held(self):
        with self.assertRaises(Hold):
            reconcile(self.path, self.arc, self.node)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT state FROM bids").fetchone()[0], BidStates.BID_ERROR)
        self.assertFalse(list(self.path.parent.glob("before-*.sqlite")))

    def test_refund_and_backup(self):
        reconcile(self.path, self.arc, self.node)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT state,in_progress,active_ind FROM bids").fetchone(),
                             (BidStates.XMR_SWAP_FAILED_REFUNDED,0,0))
        backup, = self.path.parent.glob("before-*.sqlite")
        with sqlite3.connect(backup) as db:
            self.assertEqual(db.execute("SELECT state FROM bids").fetchone()[0], BidStates.BID_ERROR)
        self.contract.call.assert_called_once()
        self.assertEqual(self.contract.call.call_args.kwargs["block"], 10)
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO bidstates(state_id,swap_ended,swap_failed,in_progress,in_error) VALUES(?,0,1,0,0)",
                       (BidStates.XMR_SWAP_FAILED_REFUNDED,))
        config = self.path.with_name("basicswap.json")
        config.write_text(json.dumps({"chainclients": {"bitcoinblake2b": {"coin_id": 23}}}))
        migrate(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT coin_from FROM offers").fetchone()[0], Coins.BTCB2)
            self.assertEqual(db.execute("SELECT state FROM bids").fetchone()[0], BidStates.XMR_SWAP_FAILED_REFUNDED)
            self.assertEqual(db.execute("SELECT value FROM kv_int WHERE key='paperclip_xbt_wallet_key_index'").fetchone()[0],23)

    def test_claim_is_not_a_refund(self):
        self.contract.call.return_value = self.claim
        self.assert_held()

    def test_unsettled(self):
        self.contract.stage.return_value = "PENDING"
        self.assert_held()

    def test_wrong_receipt(self):
        self.contract.lock_swap_id.return_value = bytes(32)
        self.assert_held()

    def test_funded_xbt(self):
        self.block_tx["vout"][0]["scriptPubKey"]["hex"] = self.script
        self.assert_held()

    def test_unconfirmed_xbt(self):
        self.pool.append("pending")
        self.assert_held()

    def test_locally_signed_xbt(self):
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO kv_string(key,value) VALUES(?,?)", ("b_lock_tx:" + self.bid.hex(),"signed"))
        self.assert_held()

    def test_node_wallet_loading(self):
        phrase = b"unit test fixture"
        self.path.with_name("recovery-phrase").write_bytes(phrase)
        name = "basicswap-xbt-" + hashlib.sha256(phrase).hexdigest()[:20]
        settings = {"wallet_name": name, "watch_wallet_name": name + "-watch"}
        existing = [name, name + "-watch"]
        loaded = {name}
        def call(method, params=None, wallet=None):
            if method == "listwalletdir":
                return {"wallets": [{"name": w} for w in existing]}
            if method == "listwallets":
                return list(loaded)
            if method == "loadwallet":
                self.assertEqual(params, [name + "-watch", True])
                loaded.add(params[0])
                return
            if method == "getwalletinfo":
                return {"walletname": wallet, "descriptors": True, "private_keys_enabled": wallet == name}
            raise AssertionError(method)
        self.node.call.side_effect = call
        with patch("arc_refund.ROOT", self.path.parent):
            load_existing_wallets(settings, self.node)
            load_existing_wallets(settings, self.node)
            self.assertEqual(sum(c.args[0]=="loadwallet" for c in self.node.call.call_args_list),1)
            existing.pop()
            with self.assertRaisesRegex(Hold, "missing"):
                load_existing_wallets(settings, self.node)

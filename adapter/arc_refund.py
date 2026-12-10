"""Reconcile one legacy XBT maker bid after a finalized Arc refund, offline."""

import fcntl
import hashlib
import json
import sqlite3
import sys
import time

from coincurve import PublicKey
from basicswap.basicswap_util import BidStates, EventLogTypes, SwapTypes
from basicswap.chainparams import Coins
from basicswap.db import Concepts, pack_state
from basicswap.interface.arc.arc import ARCInterface
from basicswap.interface.evm.keys import commitment
from basicswap.util.crypto import hash160
from node_rpc import NodeRPC
from setup_wallets import CONFIG, DATA, ROOT
from xbt_upgrade import _snapshot


class Hold(Exception):
    """Operator-visible message. Never include provider replies or key material."""


def require(condition, message):
    if not condition:
        raise Hold(message)


def candidate(db):
    rows = db.execute("""
        SELECT b.bid_id, b.amount_to, b.created_at, b.chain_b_height_start, b.states,
               e.contract_address, e.evm_addr, e.xmr_side_addr, e.xmr_pkas, e.evm_pkas,
               e.xmr_pkbs, e.evm_pkbs, e.timeout1, e.timeout2, e.timeout3, e.evm_lock_tx_id
          FROM bids b JOIN offers o USING (offer_id) JOIN evm_xmr_swaps e USING (bid_id)
         WHERE b.state=? AND o.coin_from=23 AND o.coin_to=? AND e.evm_coin=o.coin_to
           AND o.swap_type=? AND o.was_sent=1 AND b.was_received=1 AND COALESCE(b.was_sent,0)=0
           AND e.evm_lock_tx_id IS NOT NULL AND e.b_lock_tx_id IS NULL
           AND e.evm_spend_tx_id IS NULL AND b.initiate_txn_redeem IS NULL
           AND b.participate_txn_redeem IS NULL AND b.initiate_txn_refund IS NULL
           AND b.participate_txn_refund IS NULL
           AND b.plan_id IS NULL
    """, (BidStates.BID_ERROR, Coins.ARC, SwapTypes.EVM_XMR_SWAP)).fetchall()
    require(len(rows) == 1, "Expected one errored legacy XBT maker bid with an Arc lock and no recorded XBT lock.")
    bid = rows[0]
    history = bid["states"] or b""
    require(len(history) >= 24 and len(history) % 12 == 0 and
            int.from_bytes(history[-24:-20], "little") == BidStates.XMR_SWAP_SCRIPT_COIN_LOCKED and
            int.from_bytes(history[-12:-8], "little") == BidStates.BID_ERROR,
            "The bid did not fail immediately after the escrow lock.")
    bid_id = bid["bid_id"]
    error = db.execute("""SELECT event_msg FROM eventlog WHERE linked_type=? AND linked_id=?
                          AND event_type=? ORDER BY event_id DESC LIMIT 1""",
                       (Concepts.BID, bid_id, EventLogTypes.ERROR)).fetchone()
    require(error and error[0].startswith("checkQueuedActions failed: RPC error ") and
            "'code': -18" in error[0], "The recorded failure does not match the missing RPC wallet.")
    for table, predicate in (
        ("transactions", "bid_id=?"), ("xmr_swaps", "bid_id=?"), ("wallet_locked_utxos", "bid_id=?"),
        ("wallet_pending_txs", "bid_id=?"), ("evm_signed_txs", "bid_id=?"),
        ("actions", "linked_id=? AND active_ind=1"),
        ("prefunded_transactions", "used_by=? OR linked_id IN (?, (SELECT offer_id FROM bids WHERE bid_id=?))"),
    ):
        require(not db.execute(f"SELECT 1 FROM {table} WHERE {predicate} LIMIT 1",
                               (bid_id,) * predicate.count("?")).fetchone(),
                "Local transaction or recovery work exists. Keep the legacy swap available.")
    require(not db.execute("SELECT 1 FROM kv_string WHERE key=?", ("b_lock_tx:" + bid_id.hex(),)).fetchone(),
            "A signed XBT lock exists. Keep the legacy swap available.")
    return bid


def verify_arc(bid, arc):
    require(arc.usesContract(bid["contract_address"]), "The configured Arc contract differs from this swap.")
    contract = arc.getContract(bid["contract_address"])
    swap = contract.make_swap(bid["evm_addr"], bid["xmr_side_addr"], commitment(bid["xmr_pkas"]),
                              commitment(bid["evm_pkas"]), bid["timeout1"], bid["timeout2"],
                              bid["timeout3"], arc.toWei(bid["amount_to"]), int.from_bytes(bid["bid_id"], "big"))
    rpc = arc.rpc
    receipt = rpc.get_receipt(bid["evm_lock_tx_id"])
    require(receipt and receipt["status"] == 1 and receipt["transactionHash"] == bid["evm_lock_tx_id"] and
            contract.lock_swap_id(receipt) == contract.swap_id(swap),
            "The Arc lock receipt does not confirm this exact swap.")
    finalized = rpc.get_block("finalized")["number"]
    require(receipt["blockNumber"] <= finalized and contract.stage(swap, block=finalized) == "COMPLETED",
            "Arc has not finalized a settlement for this escrow. The USDC sender should check the refund window now.")
    secret = contract.call("secrets", contract.swap_id(swap), block=finalized)
    require(commitment(PublicKey.from_secret(secret).format()) == swap[3] and swap[2] != swap[3],
            "Arc does not show a finalized refund to the sender.")


def verify_xbt(bid, call):
    joint = PublicKey.combine_keys([PublicKey(bid["xmr_pkbs"]), PublicKey(bid["evm_pkbs"])]).format()
    pkh = hash160(joint).hex()
    possible = {"0014" + pkh, "76a914" + pkh + "88ac"}

    def inspect_tx(tx):
        require(bool(tx["vout"]), "Incomplete XBT transaction data.")
        for out in tx["vout"]:
            require(out["scriptPubKey"]["hex"] not in possible,
                    "An XBT payment to the swap address exists. Preserve this bid for recovery.")

    info = call("getblockchaininfo")
    tip = info["bestblockhash"]
    require(info["chain"] == "main" and info["initialblockdownload"] is False and
            info["blocks"] == info["headers"] and abs(time.time() - call("getblockheader", [tip])["time"]) < 7200,
            "The configured XBT node must be synced before recovery.")
    height = bid["chain_b_height_start"]
    require(isinstance(height, int) and 0 < height <= info["blocks"], "Missing or invalid XBT start height.")
    # Include a pre-bid margin even if the recorded start height was set late.
    while height > 0 and call("getblockheader", [call("getblockhash", [height])])["mediantime"] >= bid["created_at"] - 7200:
        height -= 1
    require(height >= info.get("pruneheight", 0), "The XBT node has pruned part of the required history.")
    previous = call("getblockhash", [height - 1]) if height else None
    for h in range(height, info["blocks"] + 1):
        block_hash = call("getblockhash", [h])
        block = call("getblock", [block_hash, 2])
        require(block["height"] == h and block["hash"] == block_hash and block.get("previousblockhash") == previous
                and block["tx"] and len(block["tx"]) == block["nTx"],
                "Incomplete XBT block history.")
        previous = block_hash
        for tx in block["tx"]:
            inspect_tx(tx)
    pool = call("getrawmempool", [False, True])
    for txid in pool["txids"]:
        inspect_tx(call("getrawtransaction", [txid, True]))
    require(call("getrawmempool", [False, True]) == pool and call("getbestblockhash") == tip == previous,
            "The XBT chain or mempool changed during verification. Run the check again.")


def reconcile(path, arc, node):
    with sqlite3.connect(path.as_uri() + "?mode=rw", uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
        marker = db.execute("SELECT value FROM kv_int WHERE key='paperclip_xbt_wire_id'").fetchone()
        require(not marker or marker[0] == 23, "This database is not on legacy XBT coin ID 23.")
        bid = candidate(db)
        verify_arc(bid, arc)
        node.verify()
        verify_xbt(bid, node.call)
        _snapshot(path)
        now = int(time.time())
        state = int(BidStates.XMR_SWAP_FAILED_REFUNDED)
        db.execute("""UPDATE bids SET state=?,state_time=?,states=?,in_progress=0,active_ind=0
                      WHERE bid_id=? AND state=?""",
                   (state, now, bid["states"] + pack_state(state, now), bid["bid_id"], BidStates.BID_ERROR))


def load_existing_wallets(wallet, node):
    name = "basicswap-xbt-" + hashlib.sha256((ROOT / "recovery-phrase").read_bytes().strip()).hexdigest()[:20]
    names = (name, name + "-watch")
    require((wallet.get("wallet_name"), wallet.get("watch_wallet_name")) == names,
            "The configured wallet names differ from this installation's XBT wallets.")
    node.verify()
    existing = {w["name"] for w in node.call("listwalletdir")["wallets"]}
    require(existing.issuperset(names), "An expected XBT wallet is missing from the node. Restore the original wallet from backup.")
    for wallet_name in names:
        if wallet_name not in node.call("listwallets"):
            node.call("loadwallet", [wallet_name, True])
        info = node.call("getwalletinfo", wallet=wallet_name)
        require(info["walletname"] == wallet_name and info["descriptors"] and
                info["private_keys_enabled"] == (wallet_name == name),
                "The XBT node returned an unexpected wallet.")


def main():
    with (ROOT / ".service.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Hold("Stop BasicSwap before running this action.")
        config = json.loads(CONFIG.read_text())
        coins = config["chainclients"]
        wallet = coins["bitcoinblake2b"]
        require(wallet.get("connection_type") == "rpc", "Select local node RPC for the XBT wallet first.")
        node = NodeRPC("xbt", json.loads((ROOT / "xbt-node-login").read_text()))
        require(wallet.get("rpchost") == node.host and int(wallet.get("rpcport", 0)) == node.port,
                "The XBT wallet must use the configured StartOS XBT node.")
        if sys.argv[1:] == ["load-wallets"]:
            load_existing_wallets(wallet, node)
            print("Both configured XBT wallets are loaded. Start BasicSwap when ready.")
            return
        require(not sys.argv[1:], "Unknown recovery action.")
        require(wallet.get("coin_id") == 23, "Only legacy XBT coin ID 23 requires this refund check.")
        require(not config.get("use_tor") and not coins["arc"].get("use_tor"),
                "This offline action cannot use a Tor-routed Arc endpoint.")
        arc = ARCInterface(coins["arc"], "mainnet")
        require(arc.onMainnetChain(), "The Arc node must be on mainnet.")
        reconcile((DATA / "db.sqlite").resolve(strict=True), arc, node)
    print("Arc refund verified. No XBT payment was found. The original database was backed up and the bid recorded as refunded. Start BasicSwap to retry the upgrade.")


if __name__ == "__main__":
    try:
        main()
    except Hold as exc:
        print(str(exc))
        sys.exit(1)
    except Exception as exc:
        print(f"Verification could not finish ({type(exc).__name__}). Check both node connections and their history. The migration remains guarded.")
        sys.exit(1)

"""Offline upgrade of the packaged XBT wallet database, before the daemon starts."""
import os
import sqlite3
import tempfile
import time
from pathlib import Path

from basicswap.chainparams import Coins, chainparams


def _snapshot(path):
    fd, name = tempfile.mkstemp(prefix="before-xbt-id-", suffix=".sqlite.tmp", dir=path.parent)
    os.close(fd)
    temporary = Path(name)
    try:
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as source:
            with sqlite3.connect(temporary) as backup:
                source.backup(backup)
                if backup.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                    raise RuntimeError("XBT upgrade database backup failed verification.")
        temporary.rename(temporary.with_suffix(""))
    finally:
        temporary.unlink(missing_ok=True)


def migrate(path):
    """Called under the package service lock. Keep old peer offers off the new wire ID."""
    path = path.resolve(strict=True)
    current = int(Coins.XBT)
    with sqlite3.connect(path.as_uri() + "?mode=rw", uri=True) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT value FROM kv_int WHERE key='paperclip_xbt_wire_id'").fetchone()
        if row == (current,):
            return
        if row is not None:
            raise RuntimeError("Unrecognized XBT database version. Restore the matching package backup.")
        # BasicSwap records its own coin display name in the local blockchain-info cache.
        # Never infer a wallet identity from an offer received over the network.
        candidates = db.execute(
            "SELECT DISTINCT coin_id FROM wallets WHERE balance_type=0 "
            "AND json_extract(wallet_data, '$.name')=?", (chainparams[Coins.XBT]["display_name"],)
        ).fetchall()
        if not candidates:
            candidates = db.execute(
                "SELECT DISTINCT a.coin_type FROM wallet_addresses a JOIN kv_string k ON k.value=a.address "
                "WHERE k.key=?", ("receive_addr_" + chainparams[Coins.XBT]["display_name"].lower(),)
            ).fetchall()
        if len(candidates) != 1 or candidates[0][0] in Coins._value2member_map_:
            raise RuntimeError("Cannot identify the previous XBT wallet. Open Wallets on the previous package, "
                               "wait for XBT to synchronize, back up the data volume and retry.")
        previous = candidates[0][0]
        pair = "coin_from=:old OR coin_to=:old"
        args = {"old": previous, "new": current, "now": int(time.time())}
        if db.execute(f"SELECT 1 FROM offers WHERE ({pair}) AND was_sent=1 AND active_ind=1 "
                      "AND expire_at>:now LIMIT 1", args).fetchone():
            raise RuntimeError("Revoke or let open XBT offers expire on the previous package before updating.")
        if db.execute(f"SELECT 1 FROM bids b JOIN offers o ON b.offer_id=o.offer_id "
                      "LEFT JOIN bidstates s ON s.state_id=b.state "
                      f"WHERE ({pair}) AND (b.in_progress=1 OR s.in_error=1 OR COALESCE(s.swap_ended,0)=0) LIMIT 1", args).fetchone():
            raise RuntimeError("Finish or recover pending XBT bids on the previous package before updating.")
        _snapshot(path)
        tables = {
            "coin_type": ("wallet_state", "wallet_addresses", "wallet_watch_only", "wallet_locked_utxos",
                          "wallet_tx_cache", "wallet_pending_txs", "addresspool", "checkedblocks"),
            "coin_id": ("wallets", "coinvolume", "coinhistory"),
        }
        for column, names in tables.items():
            for table in names:
                if db.execute(f"SELECT 1 FROM {table} WHERE {column}=:new LIMIT 1", args).fetchone():
                    raise RuntimeError("Conflicting records for the new XBT wallet. Existing records preserved.")
                db.execute(f"UPDATE {table} SET {column}=:new WHERE {column}=:old", args)
        # Discard ambiguous public listings from the live book. Keep the original messages in the backup.
        db.execute(f"CREATE TEMP TABLE discarded AS SELECT offer_id FROM offers WHERE ({pair}) "
                   "AND COALESCE(was_sent,0)=0 AND NOT EXISTS "
                   "(SELECT 1 FROM bids WHERE bids.offer_id=offers.offer_id)", args)
        for table in ("xmr_offers", "offer_tracking", "offers"):
            db.execute(f"DELETE FROM {table} WHERE offer_id IN (SELECT offer_id FROM discarded)")
        # Locally handled, finished trades are history. Their signed messages cannot be reused.
        db.execute(f"UPDATE offers SET active_ind=0, expire_at=MIN(expire_at,:now), "
                   "coin_from=CASE WHEN coin_from=:old THEN :new ELSE coin_from END, "
                   "coin_to=CASE WHEN coin_to=:old THEN :new ELSE coin_to END "
                   f"WHERE {pair}", args)
        db.execute("DELETE FROM coinrates WHERE currency_from=:old OR currency_to=:old", args)
        db.executemany("INSERT INTO kv_int (key,value) VALUES (?,?)", (
            ("paperclip_xbt_wallet_key_index", previous), ("paperclip_xbt_wire_id", current),
        ))

"""Exercise the packaged worker with isolated API and wallet fixtures."""

import contextlib
import copy
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from decimal import Decimal, ROUND_DOWN
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


from basicswap.chainparams import Coins
from basicswap.ui.util import getCoinName
from basicswap.basicswap_util import BidStates, strBidState


spec = importlib.util.spec_from_file_location("worker", "/opt/basicswap/scripts/createoffers.py")
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)
XBT, LTC = getCoinName(Coins.BTCB2), getCoinName(Coins.LTC)
OFFER = "11" * 28
BID = "22" * 28


class AMMTradingTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.args = SimpleNamespace(debug=False, statefile=str(Path(directory.name) / "state.json"))
        self.config = {
            "min_seconds_between_offers": 0, "max_seconds_between_offers": 0,
            "min_seconds_between_bids": 0, "max_seconds_between_bids": 0,
            "prune_state_delay": 0, "fee_reserve_mult": 4,
            "num_enabled_offers": 1, "num_enabled_bids": 1,
            "offers": [{
                "id": "sell", "name": "sell XBT", "coin_from": XBT, "coin_to": LTC,
                "amount": 1, "amount_step": 0.01, "amount_variable": True,
                "offer_mode": "fixed_total", "total_to_sell": 1, "minrate": 2,
                "ratetweakpercent": 0, "adjust_rates_based_on_market": "static",
                "address": "auto", "min_coin_from_amt": 0,
            }],
            "bids": [{
                "id": "buy", "name": "buy XBT", "coin_from": XBT, "coin_to": LTC,
                "amount": 1, "max_rate": 2, "min_swap_amount": 0.01,
                "min_coin_to_balance": 0, "offers_to_bid_on": "all",
            }],
        }
        worker._wallet_info_cache.clear()
        worker._fee_reserve_cache.clear()
        self.coins = [
            dict(id=int(coin), name=name, ticker=coin.name, min_amount="0.001",
                 max_amount="100000", decimal_places=8, active=True)
            for coin, name in ((Coins.BTCB2, XBT), (Coins.LTC, LTC))
        ]
        self.market_offer = {
            "offer_id": OFFER, "coin_from": XBT, "coin_to": LTC, "amount_from": "20",
            "rate": "2", "min_bid_amount": "0.1", "amount_negotiable": True,
            "addr_from": "seller", "auto_accept_type": 0, "automation_strat_id": 0,
        }
        self.own = dict(self.market_offer, amount_from="1", tracking_filled_amount="0",
                        tracking_in_flight_amount="0", tracking_remaining="1")
        self.state = {"offers": {"sell": [{"offer_id": OFFER, "time": 1}]}}
        self.sent = []
        self.identity = {}
        self.bid_state = BidStates.SWAP_COMPLETED
        self.active = []
        self.wallets = {"BTCB2": 10, "LTC": 2}
        self.actions = []
        self.calls = []
        for attr, obj in (("coins_map", {c["name"]: c for c in self.coins}),
                          ("read_json_api", self.api), ("read_json_api_wallet", self.api)):
            p = patch.object(worker, attr, obj)
            p.start()
            self.addCleanup(p.stop)
        capture = contextlib.redirect_stdout(io.StringIO())
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)

    def api(self, endpoint, data=None):
        self.calls.append(endpoint)
        if endpoint == "coins":
            return self.coins
        if endpoint == "sentoffers":
            if isinstance(self.sent, Exception):
                raise self.sent
            return self.sent
        if endpoint == "sentoffers/" + OFFER:
            return [self.own]
        if endpoint.startswith("wallets/"):
            return {"balance": str(self.wallets[endpoint[8:]]), "unconfirmed": "0"}
        if endpoint == "offerfeeestimate":
            return {"fee": "0.0001"}
        if endpoint == "offers":
            if data.get("offset", 0):
                return []
            return [self.market_offer]
        if endpoint.startswith("identities/"):
            return self.identity
        if endpoint == "validateamount":
            return str(Decimal(data["amount"]).quantize(Decimal("0.00000001"), rounding=ROUND_DOWN))
        if endpoint == "sentbids":
            return self.active
        if endpoint == "revokeoffer/" + OFFER:
            self.withdrawals.append(data)
            return {"error": "Bid negotiating"}
        if endpoint == "bids/" + BID:
            return {"bid_state": strBidState(self.bid_state), "bid_state_ind": int(self.bid_state), "expired_at": 9999999999,
                    "offer_id": "another", "coin_from": XBT, "coin_to": LTC, "amt_to": "0.5", "amt_from": "0.25"}
        if endpoint in ("offers/new", "bids/new"):
            self.actions.append((endpoint, copy.deepcopy(data)))
            return {"offer_id": "33" * 28} if endpoint == "offers/new" else {"bid_id": BID}
        raise AssertionError(f"Unexpected call: {endpoint}")

    def test_list_failure_or_unreadable_tracking_stops_repost(self):
        self.sent = [self.own]
        worker.process_offers(self.args, self.config, self.state)
        self.sent = TimeoutError()
        worker.process_offers(self.args, self.config, self.state)
        self.sent = []
        self.own.pop("tracking_in_flight_amount")
        worker.process_offers(self.args, self.config, self.state)
        self.assertEqual(self.actions, [])

    def test_same_pair_does_not_establish_ownership(self):
        self.sent = [dict(self.own, amount_from="9.5")]
        state = {}
        worker.process_offers(self.args, self.config, state)
        self.assertEqual([action for action, _ in self.actions], ["offers/new"])
        posted = Decimal(str(self.actions[0][1]["amt_from"]))
        self.assertGreater(posted, 0)
        self.assertLess(posted, Decimal("0.5"))
        self.assertEqual([r["offer_id"] for r in state["offers"]["sell"]], ["33" * 28])
        self.assertFalse(any(call.startswith("revokeoffer") for call in self.calls))

    def test_untracked_same_pair_reserves_all_available_funds(self):
        self.sent = [dict(self.own, amount_from="10")]
        worker.process_offers(self.args, self.config, {})
        self.assertFalse(self.actions)
        self.assertFalse(any(call.startswith("revokeoffer") for call in self.calls))

    def test_fixed_total_reconciles_completed_and_pending_amounts(self):
        self.own.update(is_expired=True, tracking_filled_amount="0.6", tracking_in_flight_amount="0.2")
        worker.process_offers(self.args, self.config, self.state)
        self.assertEqual(Decimal(self.actions[0][1]["total_to_sell"]), Decimal("0.2"))
        self.assertEqual(Decimal(self.actions[0][1]["amt_from"]), Decimal("0.2"))

    def test_recover_latest_durable_copy(self):
        path = Path(self.args.statefile)
        worker.write_state(str(path), self.state)
        self.state["pending_action"] = {"template": "sell", "endpoint": "offers/new"}
        worker.write_state(str(path), self.state)
        path.write_text('{"offers":')
        restored = worker.safety.load_state(str(path))
        self.assertEqual(restored, self.state)
        worker.process_offers(self.args, self.config, restored)
        self.assertFalse(self.actions)
        Path(str(path) + ".last").write_text('{"offers":{}}')
        with self.assertRaises(ValueError):
            worker.safety.load_state(str(path))

    def test_ambiguous_submission_does_not_repeat_after_restart(self):
        def timeout(endpoint, data=None):
            if endpoint == "offers/new":
                raise TimeoutError("response lost")
            return self.api(endpoint, data)
        with patch.object(worker, "read_json_api", timeout):
            worker.process_offers(self.args, self.config, {})
        state = worker.safety.load_state(self.args.statefile)
        self.assertEqual(state["pending_action"]["endpoint"], "offers/new")
        worker.process_offers(self.args, self.config, state)
        self.assertFalse(self.actions)

    def test_counterparty_policy(self):
        t = self.config["bids"][0]
        known = dict(address="seller", automation_override=0, num_sent_bids_successful=1, num_sent_bids_failed=0)
        for policy, identity, advertised, expected in [
            ("known_only", {}, 1, False), ("known_only", dict(known, num_sent_bids_successful=0), 1, False),
            ("known_only", known, 0, True), ("auto_accept_only", {}, 1, True),
            ("auto_accept_only", {}, 2, False), ("auto_accept_only", dict(known, automation_override=1), 0, False),
            ("all", dict(known, automation_override=2), 1, False), ("all", {"error":"unavailable"}, 1, False),
        ]:
            for debug in (False, True):
                with self.subTest(policy=policy, identity=identity, advertised=advertised, debug=debug):
                    self.actions.clear()
                    self.args.debug = debug
                    t["offers_to_bid_on"] = policy
                    self.identity = identity
                    self.market_offer["auto_accept_type"] = advertised
                    worker.process_bids(self.args, self.config, {})
                    self.assertEqual(bool(self.actions), expected)

    def test_size_uses_confirmed_paying_funds_after_fees(self):
        self.config["bids"][0]["use_balance_bidding"] = True
        worker.process_bids(self.args, self.config, {})
        self.assertEqual(Decimal(self.actions[0][1]["amount_from"]), Decimal("0.9998"))
        self.assertIn("wallets/LTC", self.calls)
        self.assertNotIn("wallets/BTCB2", self.calls)

    def test_size_respects_advertised_minimum_and_fixed_offers(self):
        for changes in ({"min_bid_amount": "1.0"}, {"amount_negotiable": False}):
            with self.subTest(changes=changes):
                self.market_offer.update(changes)
                worker.process_bids(self.args, self.config, {})
                self.assertFalse(self.actions)
                self.market_offer.update(min_bid_amount="0.1", amount_negotiable=True)

    def test_unresolved_commitment_from_another_template(self):
        self.bid_state = BidStates.BID_SENT
        self.active = [{"bid_id": BID}]
        self.config["bids"][0]["min_coin_to_balance"] = 0.25
        worker.process_bids(self.args, self.config, {})
        self.assertEqual(Decimal(self.actions[0][1]["amount_from"]), Decimal("0.6246"))

    def test_prebid_rate_endpoint_settlement_and_budget(self):
        self.config["offers"][0]["attempt_bids_first"] = True
        self.market_offer.update(coin_from=LTC, coin_to=XBT, rate="1.5")
        worker.process_offers(self.args, self.config, {})
        self.assertEqual([x[0] for x in self.actions], ["offers/new"])
        self.actions.clear()
        self.market_offer["rate"] = "0.5"
        state = {}
        worker.process_offers(self.args, self.config, state)
        self.assertEqual([x[0] for x in self.actions], ["bids/new"])
        self.assertEqual(Decimal(self.actions[0][1]["amount_from"]), 1)
        self.bid_state = BidStates.BID_SENT
        worker.process_offers(self.args, self.config, state)
        self.assertEqual(len(self.actions), 1)
        self.bid_state = BidStates.SWAP_COMPLETED
        self.config["offers"][0]["attempt_bids_first"] = False
        worker.process_offers(self.args, self.config, state)
        self.assertEqual(Decimal(self.actions[-1][1]["total_to_sell"]), Decimal("0.5"))

    def test_terminal_and_recovery_slots(self):
        for stage, free in ((BidStates.XMR_SWAP_FAILED_REFUNDED, True),
                            (BidStates.SWAP_COMPLETED, True),
                            (BidStates.XMR_SWAP_SCRIPT_TX_PREREFUND, False)):
            self.actions.clear()
            self.bid_state = stage
            state = {"bids": {"buy": [{"bid_id": BID, "active": True, "time": 1}]}}
            worker.process_bids(self.args, self.config, state)
            self.assertEqual(bool(self.actions), free)
            self.config["prune_state_after_seconds"] = 1
            worker.prune_script_state(100, self.args, self.config, state)
            self.assertEqual(any(x["time"] == 1 for x in state["bids"]["buy"]), not free)

    def test_disabled_template_retries_negotiation_safe_revocation(self):
        t = self.config["offers"][0]
        t["enabled"] = False
        self.sent = [self.own]
        self.withdrawals = []
        for _ in range(2):
            worker.process_offers(self.args, self.config, self.state)
        self.assertEqual(self.withdrawals, [{"refuse_if_negotiating": True}] * 2)
        self.assertFalse(self.actions)

    def test_server_rechecks_withdrawal_when_worker_is_stopped(self):
        from urllib.parse import urlencode
        from basicswap.ui import page_amm

        client = SimpleNamespace(data_dir=str(Path(self.args.statefile).parent), chain="mainnet", log=Mock(),
                                 getOffer=Mock(), getTime=lambda: 100, revokeOffer=Mock())
        t = self.config["offers"][0]
        t["enabled"] = False
        offer = SimpleNamespace(was_sent=True, active_ind=1, expire_at=200)
        client.getOffer.return_value = offer
        client.revokeOffer.side_effect = ValueError("Bid negotiating")
        worker.write_state(page_amm.get_amm_state_path(client), self.state)
        with patch.object(page_amm.threading, "Timer") as timer:
            result = page_amm.amm_config_api(client, urlencode({"config_content": json.dumps(self.config)}))
            self.assertTrue(result["success"], result)
            self.assertTrue(result["withdrawal_pending"])
            client.revokeOffer.assert_called_once_with(bytes.fromhex(OFFER), refuse_if_negotiating=True)
            client.revokeOffer.side_effect = lambda *_args, **_kwargs: setattr(offer, "active_ind", 2)
            timer.call_args.args[1]()
            self.assertEqual(client.revokeOffer.call_count, 2)
            self.assertFalse(page_amm.reconcile_disabled_offers(client))

    def test_loss_of_both_state_copies_requires_reconciliation(self):
        path = Path(self.args.statefile)
        worker.write_state(str(path), self.state)
        path.unlink()
        Path(str(path) + ".last").unlink()
        with self.assertRaises(ValueError):
            worker.safety.load_state(str(path))

    def test_legacy_name_key_does_not_revoke_enabled_offer(self):
        from basicswap.ui import page_amm

        client = SimpleNamespace(data_dir=str(Path(self.args.statefile).parent), log=Mock(),
                                 getOffer=Mock(), revokeOffer=Mock())
        worker.safety.save_config(page_amm.get_amm_config_path(client), self.config)
        legacy = {"offers": {"sell XBT": self.state["offers"]["sell"]}}
        worker.write_state(page_amm.get_amm_state_path(client), legacy)
        self.assertFalse(page_amm.reconcile_disabled_offers(client))
        client.revokeOffer.assert_not_called()

    def test_receiving_minimum_after_rate_conversion(self):
        self.coins[1]["min_amount"] = "1.00000000"
        template = self.config["offers"][0]
        for rate, accepted in ((0.999999994, False), (1, True)):
            with self.subTest(rate=rate):
                state = {}
                self.actions.clear()
                template["minrate"] = rate
                worker.process_offers(self.args, self.config, state)
                self.assertEqual(bool(self.actions), accepted)
                self.assertNotIn("pending_action", state)

    def test_native_amount_rejection_releases_intent(self):
        from basicswap import js_server
        from basicswap.util import OfferAmountError

        message = "To amount below min value for chain"
        handler = SimpleNamespace(server=SimpleNamespace(swap_client=Mock()))
        with patch.object(js_server, "postNewOffer", side_effect=OfferAmountError(message)):
            response = json.loads(js_server.js_offers(handler, ["", "json", "offers", "new"], "{}", True))
        state = {}
        with patch.object(worker, "read_json_api", return_value=response):
            with self.assertRaisesRegex(ValueError, message):
                worker.submit(self.args, state, self.config["offers"][0], "offers/new", {})
        self.assertNotIn("pending_action", worker.safety.load_state(self.args.statefile))
        worker.process_offers(self.args, self.config, state)
        self.assertEqual([x[0] for x in self.actions], ["offers/new"])

    def test_unclassified_error_still_holds_intent(self):
        state = {}
        with patch.object(worker, "read_json_api", return_value={"error": "Connection lost"}):
            with self.assertRaisesRegex(ValueError, "outcome uncertain"):
                worker.submit(self.args, state, self.config["offers"][0], "offers/new", {})
        self.assertIn("pending_action", worker.safety.load_state(self.args.statefile))

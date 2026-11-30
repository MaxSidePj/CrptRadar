"""Offline EVM monitoring, safety and trader-alert regression tests."""
import copy
import json
import time
import unittest
from unittest.mock import patch

import elysium_safety as safety
import evm_watch as watch
import fomo
import radar
from test_radar import SAFE, token

WALLET = "0x" + "1" * 40
TOKEN = "0x" + "2" * 40
POOL = "0x" + "3" * 40
QUOTE = "0x" + "4" * 40
HASH = "0x" + "a" * 64
BLOCK = "0x" + "b" * 64
CFG = {**radar.DEFAULT_CONFIG, "tracked_evm_wallets": {"31337___": WALLET},
       "evm_watch_chains": ["base"], "wallet_watch": False}


def transfer(sender, recipient, amount=100, token_address=TOKEN):
    return {"address": token_address, "topics": [watch.TRANSFER, "0x" + sender[2:].rjust(64, "0"),
                                               "0x" + recipient[2:].rjust(64, "0")],
            "data": "0x" + f"{amount:064x}", "transactionHash": HASH}


def fixture():
    tx = {"hash": HASH, "from": WALLET, "value": "0x1"}
    block = {"hash": BLOCK, "timestamp": hex(int(time.time()))}
    receipt = {"transactionHash": HASH, "blockHash": BLOCK, "blockNumber": "0x5e", "status": "0x1",
               "logs": [transfer(POOL, WALLET),
                        {"address": POOL, "topics": [next(iter(watch.SWAPS)), "0x" + "0" * 64,
                                                    "0x" + "0" * 64], "data": "0x" + "0" * 256}]}
    return tx, receipt, block


class FakeRpc:
    tx, receipt, block = None, None, None
    fail_logs = False
    chain_id = 8453
    pending = False

    def __init__(self, chain, log, limit=8):
        self.calls, self.limit, self.failed = 0, limit, False

    def call(self, method, params):
        self.calls += 1
        if self.calls > self.limit:
            raise AssertionError("RPC budget exceeded")
        if method == "eth_chainId": return hex(self.chain_id)
        if method == "eth_blockNumber": return hex(100)
        if method == "eth_getLogs":
            if self.fail_logs and params[0]["topics"][1] is None: return None
            return [transfer(POOL, WALLET)]
        if method == "eth_getTransactionByHash": return self.tx
        if method == "eth_getTransactionReceipt": return None if self.pending else self.receipt
        if method == "eth_getBlockByHash": return self.block
        raise AssertionError(method)


class EvmWatchTests(unittest.TestCase):
    def setUp(self):
        self.tx, self.receipt, self.block = fixture()

    def parse(self):
        return watch.parse_swap(self.tx, self.receipt, self.block, WALLET, "31337___", "base")

    def test_buy_and_sell_are_fomo_events_with_unknown_usd(self):
        event, = self.parse()
        self.assertEqual((event["alertType"], event["trader"]), ("buy", "31337___"))
        self.assertIsNone(event["tradeUsd"])
        self.tx["value"] = "0x0"
        self.receipt["logs"][0] = transfer(WALLET, POOL)
        self.assertEqual(self.parse()[0]["alertType"], "sell")

    def test_transfers_airdrops_lp_and_failed_transactions_are_not_buys(self):
        for change in ("no_swap", "no_spend", "failed", "other_sender", "wrong_block", "wrong_receipt", "unrelated_token"):
            self.tx, self.receipt, self.block = fixture()
            if change == "no_swap": self.receipt["logs"].pop()
            if change == "no_spend": self.tx["value"] = "0x0"
            if change == "failed": self.receipt["status"] = "0x0"
            if change == "other_sender": self.tx["from"] = POOL
            if change == "wrong_block": self.block["hash"] = HASH
            if change == "wrong_receipt": self.receipt["transactionHash"] = BLOCK
            if change == "unrelated_token": self.receipt["logs"][0] = transfer(QUOTE, WALLET)
            with self.subTest(change=change): self.assertEqual(self.parse(), [])

    def test_v3_swap_and_quote_token_spend(self):
        self.tx["value"] = "0x0"
        self.receipt["logs"].append(transfer(WALLET, POOL, token_address=QUOTE))
        self.receipt["logs"][1]["topics"][0] = list(watch.SWAPS)[1]
        self.receipt["logs"][1]["data"] = "0x" + "0" * 320
        self.assertEqual({e["alertType"] for e in self.parse()}, {"buy", "sell"})
        self.assertTrue(all(len(topic) == 66 for topic in watch.SWAPS))

    def poll(self, state, **attributes):
        attrs = {"tx": self.tx, "receipt": self.receipt, "block": self.block, **attributes}
        fake = type("ConfiguredRpc", (FakeRpc,), attrs)
        with patch.object(watch, "Rpc", fake):
            return watch.poll(state, CFG, lambda *args: None)

    def test_poll_survives_cache_roundtrip_and_deduplicates(self):
        state = {}
        events = self.poll(state)
        self.assertEqual(len(events), 1)
        fomo.absorb(state, events)
        self.assertEqual(fomo.tracked_signal(state, f"base:{TOKEN}", ["31337___"])["trader"], "31337___")
        state = json.loads(json.dumps(state))
        self.assertEqual(self.poll(state), [])
        self.assertTrue(watch.coverage(state, " @31337___ ", "base", CFG))
        self.assertFalse(watch.coverage(state, "31337___", "base", CFG, now=time.time() + 601))

    def test_null_receipt_is_retried_and_blocks_coverage(self):
        state = {}
        self.assertEqual(self.poll(state, pending=True), [])
        self.assertFalse(watch.coverage(state, "31337___", "base", CFG))
        self.assertEqual(len(self.poll(json.loads(json.dumps(state)))), 1)

    def test_partial_logs_or_wrong_chain_do_not_advance_cursor(self):
        for attrs in ({"fail_logs": True}, {"chain_id": 1}):
            state = {}
            self.assertEqual(self.poll(state, **attrs), [])
            self.assertNotIn("cursor", state["evm_monitor"][f"base:{WALLET}"])
            self.assertFalse(watch.coverage(state, "31337___", "base", CFG))

    def test_disabled_poll_uses_no_rpc_and_other_chains_have_no_gate(self):
        with patch.object(watch, "Rpc") as rpc:
            self.assertEqual(watch.poll({}, {**CFG, "evm_watch": False}, print), [])
            rpc.assert_not_called()
        self.assertIsNone(watch.coverage({}, "31337___", "solana", CFG))


class ElysiumSafetyTests(unittest.TestCase):
    def setUp(self):
        self.contract = {"source_code": "contract Example {}", "abi": [
            {"type": "function", "name": name, "stateMutability": mode}
            for name, mode in (("totalSupply", "view"), ("balanceOf", "view"), ("transfer", "nonpayable"))]}
        self.info = {"type": "ERC-20", "total_supply": "10000", "holders_count": "100"}
        self.rows = {"items": [{"address": {"hash": "0x" + f"{i:040x}"}, "value": "100"}
                               for i in range(20, 70)], "next_page_params": {"value": "100"}}
        self.details = {"creator_address_hash": WALLET}

    def check(self, rpc_bad=False):
        values = [hex(99901), "0x64", "0x2710", "0x64"]
        with patch.object(safety, "get_json", side_effect=[self.contract, self.info, self.rows, self.details]), \
                patch.object(safety.Rpc, "call", side_effect=[None] if rpc_bad else values):
            return safety.check(token(chain="elysium", address=TOKEN), CFG,
                                same_size_cluster_pct=radar.same_size_cluster_pct)

    def test_complete_data_produces_real_holder_metrics(self):
        m = self.check()
        self.assertEqual(m["holders"], 100)
        self.assertEqual(m["top10_pct"], 10)
        self.assertEqual(m["creator_pct"], 1)
        self.assertEqual(m["cluster_pct"], 50)

    def test_missing_or_unverified_data_never_passes(self):
        self.assertIsNone(self.check(rpc_bad=True))
        self.contract["source_code"] = ""
        self.assertIsNone(self.check())
        self.contract["source_code"] = "source"
        self.info["total_supply"] = "20000"
        self.assertIsNone(self.check())

    def test_custom_mint_and_proxy_are_hard_rejects(self):
        self.contract["abi"].append({"type": "function", "name": "mint", "stateMutability": "nonpayable"})
        self.contract["proxy_type"] = "eip1967"
        m = self.check()
        verdict = radar.judge_safety(m, token(chain="elysium"), CFG)
        self.assertTrue(any("mint" in r for r in verdict["rejects"]))
        self.assertTrue(any("proxy" in r for r in verdict["rejects"]))


class TraderAlertTests(unittest.TestCase):
    def test_both_traders_at_exact_minimums_get_named_alerts(self):
        for trader in ("31337___", "0xsneakky"):
            with self.subTest(trader=trader):
                state = radar.fresh_state({})
                t = token(mcap=10000, liq=8000, age_h=0.5, pc={"m5": 5, "h1": 20, "h6": 20})
                fomo.absorb(state, [{"id": trader, "chain": "solana", "tokenAddress": "abc", "trader": trader,
                                     "alertType": "buy", "ts": int(time.time() * 1000)}])
                self.assertIsNone(radar.prefilter(t, CFG, tracked=True))
                self.assertIsNotNone(radar.prefilter(t, CFG))
                gates, call = radar.tracked_lane_gates(t, SAFE, [], state, CFG)
                self.assertTrue(all(g["ok"] for g in gates), gates)
                entry = {**t, "score": 48, "verified": True, "rejects": [], "warnings": [], "safety": SAFE,
                         "links": radar.links_for(t), "gates": [{"ok": False}], "parts": {}, "why": [],
                         "tracked_gates": gates, "tracked_call": call}
                with patch.object(radar, "push", return_value=True) as push:
                    self.assertTrue(radar.maybe_alert(entry, state, CFG, 0))
                self.assertIn(trader + " alert", push.call_args.args[0])
                self.assertEqual(state["alerts"][0]["tracked_call"]["trader"], trader)
                for changes in ({"mcap": 9999}, {"liq": 7999}):
                    other = radar.fresh_state(copy.deepcopy({"fomo": state["fomo"]}))
                    bad_gates, _ = radar.tracked_lane_gates({**t, **changes}, SAFE, [], other, CFG)
                    self.assertFalse(all(g["ok"] for g in bad_gates))

    def test_elysium_and_robinhood_feed_chain_names_and_ids(self):
        for chain, expected in (("elysium", "elysium"), (99901, "elysium"), ("99901", "elysium"),
                                (4663, "robinhood"), ("4663", "robinhood")):
            state = {}
            fomo.absorb(state, [{"id": "e", "chain": chain, "tokenAddress": TOKEN,
                                 "trader": "31337___", "alertType": "buy", "ts": int(time.time() * 1000)}])
            self.assertIsNotNone(fomo.tracked_signal(state, f"{expected}:{TOKEN}", ["31337___"]))


if __name__ == "__main__":
    unittest.main()

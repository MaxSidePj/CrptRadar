"""Read-only EVM swap monitoring; cursors and pending receipts survive cache restores.

Only signed, successful transactions with Uniswap V2/V3-compatible Swap logs and
wallet token balance changes are signals. No keys, signing or paid APIs are used.
Other swap/launchpad formats and account-abstraction wallets need the FOMO feed.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request

VERSION = 2
NETWORKS = {
    "base": (8453, "https://mainnet.base.org"),
    "robinhood": (4663, "https://rpc.mainnet.chain.robinhood.com"),
    "elysium": (99901, "https://rpc.elysium.kinetiq.xyz"),
}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
SWAPS = {
    "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822": 4,
    "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67": 5,
}


def address(value):
    value = str(value or "").lower()
    return value if re.fullmatch(r"0x[0-9a-f]{40}", value) else None


def handle(value):
    return str(value or "").strip().lstrip("@").casefold()


def number(value):
    try:
        return int(value, 16) if isinstance(value, str) and value.startswith("0x") else int(value)
    except (ValueError, TypeError):
        return -1


class Rpc:
    def __init__(self, chain, log, limit=8):
        self.chain, self.log, self.limit = chain, log, limit
        self.calls, self.last, self.failed = 0, 0.0, False
        self.url = os.environ.get(chain.upper() + "_RPC_URL") or NETWORKS[chain][1]

    def call(self, method, params):
        if self.calls >= self.limit or self.failed:
            return None
        time.sleep(max(0, self.last + 0.3 - time.time()))
        self.last, self.calls = time.time(), self.calls + 1
        body = json.dumps({"jsonrpc": "2.0", "id": self.calls, "method": method, "params": params}).encode()
        request = urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json",
                                                                    "User-Agent": "GemRadar"})
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                data = json.load(response)
            if not isinstance(data, dict) or data.get("error"):
                self.failed = True
                self.log(f"EVM watch {self.chain}: RPC rejected {method}")
                return None
            return data.get("result")
        except Exception as error:
            self.failed = True
            self.log(f"EVM watch {self.chain}: {type(error).__name__}; retry next cycle")
            return None


def parse_swap(tx, receipt, block, wallet, trader, chain):
    """Return FOMO-shaped events; raw token quantities never become USD estimates."""
    wallet = address(wallet)
    if (not wallet or not isinstance(tx, dict) or not isinstance(receipt, dict)
            or not isinstance(block, dict) or address(tx.get("from")) != wallet
            or number(receipt.get("status")) != 1
            or tx.get("hash") != receipt.get("transactionHash")
            or receipt.get("blockHash") != block.get("hash")):
        return []
    timestamp = number(block.get("timestamp"))
    if timestamp <= 0:
        return []
    logs = receipt.get("logs") or []
    pools = set()
    for row in logs:
        topics = row.get("topics") or []
        words = SWAPS.get(topics[0].lower()) if topics else None
        if words and len(topics) == 3 and len(row.get("data", "")) == 2 + 64 * words:
            pool = address(row.get("address"))
            if pool:
                pools.add(pool)
    if not pools:
        return []
    deltas, pool_tokens = {}, set()
    for row in logs:
        topics = row.get("topics") or []
        data, token = row.get("data", ""), address(row.get("address"))
        if (len(topics) != 3 or topics[0].lower() != TRANSFER or not token
                or len(data) != 66 or any(len(t) != 66 for t in topics[1:])):
            continue
        sender, recipient = address("0x" + topics[1][-40:]), address("0x" + topics[2][-40:])
        amount = number(data)
        if amount <= 0:
            continue
        if sender in pools or recipient in pools:
            pool_tokens.add(token)
        if sender == wallet:
            deltas[token] = deltas.get(token, 0) - amount
        if recipient == wallet:
            deltas[token] = deltas.get(token, 0) + amount
    # An inbound token alone could be an airdrop attached to a transaction.
    spent = number(tx.get("value", "0x0")) > 0 or any(v < 0 for v in deltas.values())
    return [{"id": f"evm:{chain}:{tx['hash']}:{token}:{handle(trader)}",
             "alertType": "buy" if delta > 0 else "sell", "chain": chain,
             "tokenAddress": token, "token": "?", "trader": handle(trader),
             "ts": timestamp * 1000, "tradeUsd": None, "source": "direct_evm_wallet"}
            for token, delta in deltas.items() if delta and token in pool_tokens and (delta < 0 or spent)]


def coverage(state, trader, chain, cfg, now=None):
    if not cfg.get("evm_watch") or chain not in cfg.get("evm_watch_chains", []):
        return None
    wallets = [address(w) for h, w in (cfg.get("tracked_evm_wallets") or {}).items()
               if handle(h) == handle(trader)]
    if not wallets:
        return None
    current = time.time() if now is None else now
    return all(w and (state.get("evm_monitor", {}).get(f"{chain}:{w}") or {}).get("ready")
               and 0 <= current - state["evm_monitor"][f"{chain}:{w}"].get("checked", 0) <= 600
               for w in wallets)


def poll(state, cfg, log):
    """Rotate wallet/chain pairs within a global request budget; retry incomplete work.

    First scan covers the last 2,000 blocks (configurable). Both log directions
    must succeed before a cursor advances. Null receipts and pending parses block
    coverage, and confirmed receipts are deduplicated across runs.
    """
    if not cfg.get("evm_watch") or not cfg.get("tracked_lane"):
        return []
    watched = {handle(h) for h in cfg.get("tracked_traders", [])}
    jobs = [(chain, h, address(w)) for chain in cfg.get("evm_watch_chains", []) if chain in NETWORKS
            for h, w in (cfg.get("tracked_evm_wallets") or {}).items() if handle(h) in watched and address(w)]
    if not jobs:
        return []
    index = state.get("evm_rotation", 0) % len(jobs)
    state["evm_rotation"] = index + 1
    chain, trader, wallet = jobs[index]
    st = state.setdefault("evm_monitor", {}).setdefault(f"{chain}:{wallet}", {"pending": [], "seen": {}})
    st["ready"] = False
    rpc = Rpc(chain, log, max(7, min(int(cfg.get("evm_rpc_calls_per_cycle", 8)), 16)))
    if number(rpc.call("eth_chainId", [])) != NETWORKS[chain][0]:
        log(f"EVM watch {chain}: chain ID unavailable or incorrect")
        return []
    latest = number(rpc.call("eth_blockNumber", []))
    if latest < 6:
        return []
    head = latest - 6
    lookback = max(1, min(int(cfg.get("evm_bootstrap_blocks", 2000)), 100000))
    start = st.get("cursor", max(-1, head - lookback)) + 1
    span = max(1, min(st.get("span", 2000), 2000))
    end = min(head, start + span - 1)
    scanned = False
    if start <= end:
        topic = "0x" + wallet[2:].rjust(64, "0")
        rows = []
        for topics in ([TRANSFER, topic], [TRANSFER, None, topic]):
            batch = rpc.call("eth_getLogs", [{"fromBlock": hex(start), "toBlock": hex(end), "topics": topics}])
            if not isinstance(batch, list):
                st["span"] = max(1, span // 2)
                return []  # Preserve cursor until BOTH directions have succeeded.
            rows.extend(batch)
        pending = {r["hash"] for r in st["pending"]}
        for row in rows:
            tx_hash = row.get("transactionHash")
            if tx_hash and not row.get("removed") and tx_hash not in st["seen"] and tx_hash not in pending:
                st["pending"].append({"hash": tx_hash, "queued": time.time()})
                pending.add(tx_hash)
        st["cursor"] = end
        scanned = True
    events = []
    cutoff = time.time() - cfg.get("tracked_max_signal_hours", 2) * 3600
    for row in list(st["pending"]):
        if rpc.calls + 3 > rpc.limit:
            break
        receipt = rpc.call("eth_getTransactionReceipt", [row["hash"]])
        tx = rpc.call("eth_getTransactionByHash", [row["hash"]])
        if not isinstance(receipt, dict) or not isinstance(tx, dict) or not receipt.get("blockHash"):
            continue
        block = rpc.call("eth_getBlockByHash", [receipt["blockHash"], False])
        if not isinstance(block, dict) or number(block.get("timestamp")) <= 0:
            continue
        if number(receipt.get("blockNumber")) > head or receipt.get("blockHash") != block.get("hash"):
            continue
        timestamp = number(block["timestamp"])
        if cutoff <= timestamp <= time.time():
            events.extend(parse_swap(tx, receipt, block, wallet, trader, chain))
        st["seen"][row["hash"]] = timestamp
        st["pending"].remove(row)
    st["seen"] = {key: ts for key, ts in st["seen"].items() if ts >= time.time() - 7 * 86400}
    # Old unresolved transactions are discarded only after their signal window expires.
    st["pending"] = [row for row in st["pending"] if row["queued"] >= cutoff]
    st["ready"] = not rpc.failed and (scanned or start > head) and st.get("cursor", -1) >= head and not st["pending"]
    if st["ready"]:
        st["checked"] = time.time()
    state.setdefault("stats", {}).setdefault("evm_watch", {})[f"{chain}:{handle(trader)}"] = {
        "ready": st["ready"], "pending": len(st["pending"]), "checked": st.get("checked"),
        "cursor": st.get("cursor"), "head": head}
    log(f"EVM watch {trader} on {chain}: {len(events)} events, {len(st['pending'])} pending; "
        f"{'caught up' if st['ready'] else 'waiting for RPC/history'}")
    return events

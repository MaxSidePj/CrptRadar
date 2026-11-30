"""Conservative Elysium contract and holder checks for the filtered trader lane.

Uses verified Blockscout source/ABI and read-only RPC calls. Missing/incomplete
data returns None, never a safe-looking empty result. This is a risk filter,
not sell simulation or a contract audit; unsupported contracts are rejected.
"""
from __future__ import annotations

import json
import os
import urllib.request

from evm_watch import NETWORKS, Rpc, address, number

VERSION = 1
CHAIN = "elysium"
EXPLORER = "https://elysium.kinetiq.xyz"
DEAD = {"0x" + "0" * 40, "0x" + "0" * 36 + "dead"}
# Custom state-changing functions are not assumed safe based on their names.
WRITES = {"approve", "transfer", "transferFrom", "increaseAllowance", "decreaseAllowance",
          "permit", "burn", "burnFrom", "renounceOwnership", "transferOwnership"}


def get_json(url):
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "GemRadar", "Accept": "application/json"})
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)
    except Exception:
        return None


def check(t, cfg, *, same_size_cluster_pct):
    if t.get("chain") != CHAIN or not address(t.get("address")):
        return None
    token = address(t["address"])
    base = (os.environ.get("ELYSIUM_EXPLORER_URL") or cfg.get("elysium_explorer_url") or EXPLORER).rstrip("/")
    contract = get_json(f"{base}/api/v2/smart-contracts/{token}")
    info = get_json(f"{base}/api/v2/tokens/{token}")
    distribution = get_json(f"{base}/api/v2/tokens/{token}/holders")
    details = get_json(f"{base}/api/v2/addresses/{token}")
    if not all(isinstance(row, dict) for row in (contract, info, distribution, details)):
        return None
    abi = contract.get("abi")
    rows = distribution.get("items")
    if (not contract.get("source_code") or not isinstance(abi, list) or not abi
            or not isinstance(rows, list) or not rows or info.get("type") != "ERC-20"):
        return None
    functions = {row.get("name"): row for row in abi if row.get("type") == "function"}
    if not {"totalSupply", "balanceOf", "transfer"}.issubset(functions):
        return None
    creator = address(details.get("creator_address_hash"))
    if not creator:
        return None
    rpc = Rpc(CHAIN, lambda *args: None, limit=8)
    if number(rpc.call("eth_chainId", [])) != NETWORKS[CHAIN][0]:
        return None
    block = rpc.call("eth_blockNumber", [])
    if number(block) < 0:
        return None

    def call(data):
        return rpc.call("eth_call", [{"to": token, "data": data}, block])

    supply = number(call("0x18160ddd"))
    if supply <= 0 or supply != number(info.get("total_supply")):
        return None

    def balance(wallet):
        result = number(call("0x70a08231" + wallet[2:].rjust(64, "0")))
        return result / supply * 100 if result >= 0 else None

    creator_pct = balance(creator)
    if creator_pct is None:
        return None
    owner, owner_pct = None, 0.0
    if "owner" in functions:
        value = call("0x8da5cb5b")
        owner = address("0x" + value[-40:]) if isinstance(value, str) and len(value) == 66 else None
        if owner is None:
            return None
        owner_pct = 0.0 if owner in DEAD else creator_pct if owner == creator else balance(owner)
        if owner_pct is None:
            return None
    risks = []

    def danger(text):
        risks.append({"name": text, "level": "danger"})

    if contract.get("proxy_type") or contract.get("implementations") or details.get("proxy_type"):
        danger("Upgradeable proxy: implementation safety is not verified")
    for entry in abi:
        if entry.get("type") in ("fallback", "receive"):
            danger("Custom fallback/receive code requires manual review")
        if (entry.get("type") == "function" and entry.get("stateMutability") not in ("view", "pure")
                and entry.get("name") not in WRITES):
            danger(f"Custom writable function requires review: {entry.get('name')}")
    if info.get("reputation") == "scam":
        danger("Explorer marks token as a scam")
    pcts, total, excluded = [], 0, 0
    for row in rows:
        holder = row.get("address") or {}
        wallet, amount = address(holder.get("hash")), number(row.get("value"))
        if not wallet or amount < 0:
            return None
        total += amount
        if wallet in DEAD:
            excluded += 1
            continue
        # Exclude only verified, recognized pool contracts; unknown contract
        # balances count toward concentration just like an ordinary wallet.
        name = holder.get("name") or ""
        if holder.get("is_contract") and holder.get("is_verified") and name in ("UniswapV2Pair", "UniswapV3Pool"):
            pool = get_json(f"{base}/api/v2/smart-contracts/{wallet}")
            names = {e.get("name") for e in (pool or {}).get("abi") or [] if e.get("type") == "function"}
            if pool and pool.get("source_code") and {"factory", "token0", "token1", "swap"}.issubset(names):
                excluded += 1
                continue
        pcts.append(amount / supply * 100)
    count = number(info.get("holders_count"))
    if count < len(rows) or total > supply or (distribution.get("next_page_params") and len(pcts) < 10):
        return None
    return {"source": "Elysium on-chain", "open_source": True,
            "top10_pct": sum(sorted(pcts, reverse=True)[:10]), "max_holder_pct": max(pcts, default=0),
            "creator_pct": creator_pct, "owner_pct": owner_pct,
            "cluster_pct": same_size_cluster_pct(pcts), "holders": max(0, count - excluded),
            "holder_data_suspect": False, "risks": risks,
            "renounced": owner in DEAD if owner else None,
            "limitations": ["No sell simulation, tax measurement, or insider-link analysis"],
            "checked_block": number(block)}

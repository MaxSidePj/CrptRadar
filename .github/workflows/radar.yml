#!/usr/bin/env python3
"""GemRadar - early crypto token scanner with scam checks and ntfy alerts.

Runs on GitHub Actions. Each run scans repeatedly for RUN_SECONDS, then writes
state/state.json and the dashboard in site/.

Free data sources (no API keys):
  GeckoTerminal   new pools + trending pools on every chain it indexes
  DexScreener     market data, socials, paid profiles, boosts, community takeovers
  GoPlus          contract safety + holders for EVM chains and Tron
  RugCheck        Solana safety, holders, insider networks (bubblemap-style clusters)
  trench.bot      Solana bundle check (best effort; often unavailable)
  fxtwitter       X account followers / age (X's own API is not free)
  fomoapi.io      FOMO app: public trades of FOMO users + FOMO trending board (unofficial)
  4chan /biz/     mention count
  CoinGecko       trending list

Environment variables:
  NTFY_TOPIC     your secret ntfy topic (no push if empty)
  DASHBOARD_URL  link to your dashboard
  RUN_SECONDS    how long one run keeps scanning (default 660)
  CYCLE_SECONDS  pause between scans (default 90)
  DRY_RUN=1      score and print, never push
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import fomo
import fomo_chain
import wallet_watch

import evm_watch
import elysium_safety

ROOT = Path(__file__).resolve().parent
CONFIG_FILE = ROOT / "config.json"
ALERTS_FILE = ROOT / "state" / "alerts.json"   # committed to git (small, changes only on alerts)
CACHE_FILE = ROOT / "cache" / "radar.json"     # kept with actions/cache (watch pool, board, caches)
FOMO_BUY_KEYS = ("fomo_buy_notified", "fomo_buy_pending", "fomo_buy_coins_notified")
ALERT_KEYS = ("alerted", "alerts", "welcomed", "heartbeat") + FOMO_BUY_KEYS

# Free-tier ceilings (never exceeded, whatever config.json says)
NTFY_DAILY_CEILING = 60      # ntfy.sh free/anonymous allows 250 messages a day
MAX_DEEP_CHECKS = 15         # GoPlus / RugCheck calls per cycle
WEB_FILES = ("index.html", "app.js", "style.css", "manifest.webmanifest",
             "icon-180.png", "icon-192.png", "icon-512.png")
SITE_DIR = ROOT / "site"

DEFAULT_CONFIG = {
    "alert_min_score": 65,
    "exceptional_score": 85,
    "max_alerts_per_day": 40,
    "max_alerts_per_cycle": 2,
    "gem_max_age_hours": 72,
    "runner_max_age_hours": 720,
    "min_alert_age_hours": 6,
    "min_observed_hours": 3,
    "max_drawdown_pct": 45,
    "fomo_fast_lane": True,
    "fomo_fast_min_buyers": 3,
    "fomo_fast_min_score": 55,
    "tracked_lane": True,
    "tracked_traders": ["0xsneakky", "31337___"],
    "tracked_min_score": 40,
    "tracked_max_signal_hours": 2,
    "tracked_min_observed_minutes": 0,
    "tracked_min_age_minutes": 0,
    "tracked_min_mcap_usd": 10000,
    "tracked_min_liquidity_usd": 8000,
    "tracked_max_mcap_usd": 1000000,
    "tracked_max_rise": 1.5,
    "tracked_max_per_day": 3,
    "wallet_watch": True,
    "tracked_solana_wallets": {"0xsneakky": "FfztZq1outrYfyYbKw5P4LGo4xUc4XYEdf7o91UdS7qu",
                               "31337___": "H7PKyDYaESrpuZEMcPv7wjCnSjYA5R3n4i11bRKZFB2E"},
    "evm_watch": True,
    "tracked_evm_wallets": {"31337___": "0xc9cafef2258a07f8455da92438360318b34848e2"},
    "evm_watch_chains": ["robinhood", "base", "elysium"],
    "evm_rpc_calls_per_cycle": 8,
    "wallet_rpc_calls_per_cycle": 8,
    "smart_money_lane": True,
    "smart_min_holders": 2,
    "smart_min_top_traders": 1,
    "smart_min_score": 50,
    "smart_max_runup_6h_pct": 100,
    "smart_min_fresh_buyers": 2,
    "smart_max_age_hours": 336,
    "smart_max_mcap_usd": 1000000,
    "smart_max_rise_since_spotted": 2.5,
    "smart_max_per_day": 5,
    "max_runup_1h_pct": 100,
    "max_runup_6h_pct": 200,
    "project_lane": True,
    "project_min_quality": 5,
    "project_min_fomo_holders": 1,
    "project_max_mcap_usd": 1500000,
    "project_min_recovery_pct": 15,
    "project_min_score": 40,
    "project_max_per_day": 3,
    "early_lane": True,
    "early_min_quality": 6,
    "early_min_age_hours": 1,
    "early_max_age_hours": 6,
    "early_max_mcap_usd": 5000000,
    "early_min_liquidity_usd": 40000,
    "early_min_liq_to_mcap_pct": 5,
    "early_min_buyers_1h": 100,
    "early_max_top10_pct": 25,
    "early_max_dev_pct": 3,
    "early_max_cluster_pct": 8,
    "early_max_drawdown_pct": 30,
    "early_max_runup_1h_pct": 150,
    "early_min_score": 45,
    "early_max_per_day": 3,
    "fresh_lane": True,
    "fresh_min_age_minutes": 15,
    "fresh_max_age_hours": 24,
    "fresh_min_mcap_usd": 3000,
    "fresh_max_mcap_usd": 150000,
    "fresh_min_buys_1h": 25,
    "fresh_min_holders": 40,
    "fresh_min_quality": 6,
    "fresh_min_x_account_age_days": 7,
    "fresh_max_top10_pct": 30,
    "fresh_max_single_holder_pct": 8,
    "fresh_max_dev_pct": 5,
    "fresh_max_cluster_pct": 12,
    "fresh_max_drawdown_pct": 40,
    "fresh_max_per_day": 4,
    "fresh_info_lookups_per_cycle": 4,
    "fresh_deep_checks_per_cycle": 4,
    "viral_lane": True,
    "viral_min_age_hours": 6,
    "viral_max_age_days": 21,
    "viral_min_mcap_usd": 20000,
    "viral_max_mcap_usd": 1500000,
    "viral_min_liquidity_usd": 10000,
    "viral_min_followers": 1000,
    "viral_min_followers_per_day": 150,
    "viral_max_account_age_days": 60,
    "viral_min_growth_24h_pct": 15,
    "viral_min_holders": 300,
    "viral_max_top10_pct": 30,
    "viral_max_per_day": 3,
    "viral_x_lookups_per_cycle": 6,
    "viral_deep_checks_per_cycle": 3,
    "new_chains":["robinhood", "hyperevm", "hyperliquid", "monad", "abstract", "plasma", "megaeth", "unichain", "sonic", "berachain", "ink", "soneium", "worldchain", "stable", "story", "arc", "katana", "plume"],
    "tech_keywords": ["launchpad", "pad", "launch", "pay", "payment", "swap", "dex", "ai", "agent", "protocol", "labs", "bridge", "terminal", "bot", "network", "layer", "zk", "depin", "rwa", "oracle", "wallet", "exchange", "perp", "stake", "yield", "infra", "compute", "gpu", "platform", "app", "trading", "defi", "chain", "robinhood"],
    "min_liquidity_usd": 12000,
    "min_mcap_usd": 30000,
    "max_mcap_usd": 50000000,
    "min_txns_1h": 60,
    "min_volume_1h_usd": 5000,
    "max_top10_pct": 35,
    "max_single_holder_pct": 12,
    "max_creator_pct": 8,
    "max_insider_pct": 20,
    "max_bundle_pct": 20,
    "max_tax_pct": 10,
    "deep_checks_per_cycle": 12,
    "gt_new_pool_pages": 4,
    "gt_trending_networks": ["solana", "base", "bsc", "robinhood", "eth"],
    "watch_rechecks_per_cycle": 900,
    "chains_only": [],
    "chains_excluded": [],
    "quiet_hours_utc": [],
}

# DexScreener chain id -> GoPlus chain id (EVM + Tron). Solana uses RugCheck.
GOPLUS_CHAIN = {
    "ethereum": "1", "bsc": "56", "arbitrum": "42161", "polygon": "137", "base": "8453",
    "optimism": "10", "avalanche": "43114", "zksync": "324", "linea": "59144",
    "mantle": "5000", "unichain": "130", "scroll": "534352", "cronos": "25",
    "gnosischain": "100", "tron": "tron", "robinhood": "4663", "monad": "143",
    "sonic": "146", "abstract": "2741", "berachain": "80094", "worldchain": "480",
    "soneium": "1868", "blast": "81457", "xlayer": "196", "opbnb": "204",
    "story": "1514", "plasma": "9745", "merlin": "4200", "manta": "169",
    "hashkey": "177", "morph": "2818", "stable": "988",
}
# GeckoTerminal network id -> DexScreener chain id (unknown ids pass through).
GT_TO_DS = {
    "eth": "ethereum", "polygon_pos": "polygon", "avax": "avalanche", "sui-network": "sui",
    "world-chain": "worldchain", "zksync": "zksync", "xdai": "gnosischain",
    "arbitrum": "arbitrum", "optimism": "optimism", "cro": "cronos", "ftm": "fantom",
    "hyperevm": "hyperevm", "x-layer": "xlayer", "opbnb": "opbnb", "manta-pacific": "manta",
    "berachain": "berachain", "sonic": "sonic", "abstract": "abstract",
}
BUBBLEMAPS_CHAIN = {"ethereum": "eth", "solana": "solana", "bsc": "bsc", "base": "base",
                    "polygon": "polygon", "arbitrum": "arbitrum", "avalanche": "avalanche",
                    "sonic": "sonic", "ton": "ton", "tron": "tron", "optimism": "optimism"}
DEAD_ADDRESSES = {"0x0000000000000000000000000000000000000000",
                  "0x000000000000000000000000000000000000dead"}
STABLE_OR_MAJOR = {"USDC", "USDT", "WETH", "WBNB", "SOL", "WSOL", "ETH", "BNB", "DAI", "USD1",
                   "USDE", "FDUSD", "WBTC", "BTCB", "CBBTC", "USDG", "PYUSD", "TRX", "TON"}
# Launchpad bonding curves: DexScreener reports no liquidity for these (the curve itself is the liquidity).
CURVE_DEXES = {"pumpfun", "moonshot", "launchlab", "raydiumlaunchlab", "letsbonk", "bonkfun", "boop",
               "believe", "heaven", "fourmeme", "meteoradbc"}
# Website links that are not a project's own site.
NOT_A_WEBSITE = ("x.com", "twitter.com", "t.me", "pump.fun", "dexscreener.com", "linktr.ee", "instagram.com",
                 "tiktok.com", "youtube.com", "youtu.be", "facebook.com", "reddit.com", "geckoterminal.com",
                 "birdeye.so", "solscan.io", "discord.gg", "discord.com", "letsbonk.fun", "bonk.fun")

UA = "Mozilla/5.0 (GemRadar; +https://github.com)"
try:
    import certifi
    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except Exception:  # pragma: no cover
    SSL_CTX = ssl.create_default_context()

LOG_PREFIX = ""


def log(*a):
    print(LOG_PREFIX, *a, flush=True)


def now() -> float:
    return time.time()


def fnum(v, default=0.0) -> float:
    try:
        if v is None or v == "":
            return default
        x = float(v)
        return x if math.isfinite(x) else default
    except (TypeError, ValueError):
        return default


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def logscale(value, lo, hi):
    """0 at <=lo, 1 at >=hi, logarithmic in between."""
    if value <= lo:
        return 0.0
    return clamp(math.log10(value / lo) / math.log10(hi / lo))


# --------------------------------------------------------------------------- http

class Http:
    """Tiny HTTP client with per-host pacing and call counting."""

    def __init__(self):
        self.last = {}
        self.calls = {}
        self.min_gap = {"api.geckoterminal.com": 4.0, "api.gopluslabs.io": 2.1,
                        "api.rugcheck.xyz": 0.8, "api.fxtwitter.com": 0.6,
                        "api.dexscreener.com": 0.25, "trench.bot": 1.0}
        self.dead_until = {}

    def get_json(self, url, timeout=20, retries=1):
        host = urllib.parse.urlparse(url).netloc
        if self.dead_until.get(host, 0) > now():
            return None
        gap = self.min_gap.get(host, 0.3)
        wait = self.last.get(host, 0) + gap - now()
        if wait > 0:
            time.sleep(wait)
        for attempt in range(retries + 1):
            self.last[host] = now()
            self.calls[host] = self.calls.get(host, 0) + 1
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r:
                    return json.loads(r.read().decode("utf-8", "replace"))
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < retries:
                    time.sleep(15)
                    continue
                if e.code in (404, 400):
                    return None
                if e.code >= 500 or e.code in (403, 429):
                    # back off from this host for a while
                    self.dead_until[host] = now() + (60 if e.code == 429 else 900 if host == "trench.bot" else 300)
                log(f"  http {e.code} {host}")
                return None
            except Exception as e:
                if attempt < retries:
                    time.sleep(2)
                    continue
                log(f"  http error {host}: {type(e).__name__}")
                self.dead_until[host] = now() + (900 if host == "trench.bot" else 30)
                return None
        return None


# --------------------------------------------------------------------------- config / state

def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_FILE.exists():
        try:
            user = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            cfg.update({k: v for k, v in user.items() if not k.startswith("_")})
        except Exception as e:
            log(f"config.json unreadable ({e}); using defaults")
    return cfg


def load_state():
    state = {}
    for f in (CACHE_FILE, ALERTS_FILE):
        if f.exists():
            try:
                state.update(json.loads(f.read_text(encoding="utf-8")))
            except Exception as e:
                log(f"{f.name} unreadable ({e})")
    # Backup copy from the run cache: if a run starts from an older copy of the repository, coins that
    # were already alerted are still known, so nobody gets the same notification twice.
    alerted = state.setdefault("alerted", {})
    for k, v in (state.pop("alerted_backup", None) or {}).items():
        alerted.setdefault(k, v)
    alerts = {a["key"]: a for a in state.get("alerts") or []}
    removed = set(state.pop("removed_backup", None) or [])
    for a in state.pop("alerts_backup", None) or []:
        if a["key"] not in alerts and a["key"] not in removed:
            alerts[a["key"]] = a
    state["alerts"] = sorted(alerts.values(), key=lambda a: a.get("ts", 0), reverse=True)
    # Both repository state and the run cache protect watchlist trades against replay.
    for field in FOMO_BUY_KEYS:
        state.setdefault(field, {}).update(state.pop(field + "_backup", None) or {})
    for eid in state["fomo_buy_notified"]:
        state["fomo_buy_pending"].pop(eid, None)
    return state


def fresh_state(state):
    state.setdefault("alerted", {})      # key -> alert record
    state.setdefault("alerts", [])       # newest first
    state.pop("snapshots", None)
    state.setdefault("history", {})      # key -> {"first", "peak", "peak_ts", "trend_hits", "snaps": [[ts, mcap, liq, vol_h1, buys_h1, holders]]}
    state.setdefault("safety_cache", {}) # key -> {"ts", "data"}
    state.setdefault("x_cache", {})      # handle -> {"ts", "data"}
    state.setdefault("x_hist", {})       # handle -> [[ts, followers], ...] (8 days)
    state.setdefault("board", [])
    state.setdefault("rejected", [])
    state.setdefault("stats", {})
    state.setdefault("watch", {})        # key -> [chain, address, symbol, first_seen, last_checked, misses]
    return state


def prune_state(state, cfg):
    t = now()
    keep_s = cfg["runner_max_age_hours"] * 3600 + 86400
    state["history"] = {k: h for k, h in state["history"].items() if h["snaps"] and t - h["snaps"][-1][0] < 24 * 3600}
    state["safety_cache"] = {k: v for k, v in state["safety_cache"].items() if t - v["ts"] < 6 * 3600}
    state["x_cache"] = {k: v for k, v in state["x_cache"].items() if t - v["ts"] < 24 * 3600}
    state["gt_info"] = {k: v for k, v in (state.get("gt_info") or {}).items() if t - v["ts"] < 24 * 3600}
    xh = state.get("x_hist") or {}
    for h in list(xh):
        xh[h] = [p for p in xh[h] if t - p[0] < 8 * 86400]
        if not xh[h]:
            del xh[h]
    state["x_hist"] = xh
    state["alerted"] = {k: v for k, v in state["alerted"].items() if t - v["ts"] < max(keep_s, 30 * 86400)}
    state["alerts"] = state["alerts"][:150]
    state["fomo_spotted"] = {k: v for k, v in (state.get("fomo_spotted") or {}).items() if t - v["ts"] < 30 * 86400}
    state["tracked_quotes"] = {k: v for k, v in state.get("tracked_quotes", {}).items() if t - v["ts"] < 86400}
    state["tracked_audit"] = [r for r in state.get("tracked_audit", []) if t - r["ts"] < 7 * 86400][-5000:]
    state["fomo_buy_notified"] = {k: ts for k, ts in state.get("fomo_buy_notified", {}).items()
                                  if t - ts < 30 * 86400}
    w = state["watch"]
    if len(w) > 5000:
        for k in sorted(w, key=lambda k: w[k][3])[:len(w) - 5000]:
            del w[k]


def _write_json(path, obj, indent=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, indent=indent, separators=None if indent else (",", ":"), ensure_ascii=False)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def save_state(state):
    _write_json(ALERTS_FILE, {k: state[k] for k in ALERT_KEYS if k in state}, indent=1)
    cache = {k: v for k, v in state.items() if k not in ALERT_KEYS}
    cache["alerted_backup"] = state.get("alerted", {})
    cache["alerts_backup"] = state.get("alerts", [])
    for field in FOMO_BUY_KEYS:
        cache[field + "_backup"] = state.get(field, {})
    cache["removed_backup"] = [k for k in state.get("alerted", {}) if k not in {a["key"] for a in state.get("alerts", [])}]
    _write_json(CACHE_FILE, cache)


# --------------------------------------------------------------------------- helpers

def norm_addr(chain, addr):
    addr = (addr or "").strip()
    return addr.lower() if addr.startswith("0x") else addr


def token_key(chain, addr):
    return f"{chain}:{norm_addr(chain, addr)}"


def ds_chain_from_gt(network):
    return GT_TO_DS.get(network, network)


def chain_allowed(chain, cfg):
    if cfg.get("chains_only") and chain not in cfg["chains_only"]:
        return False
    return chain not in (cfg.get("chains_excluded") or [])


def parse_x_handle(url):
    """Handle of the coin's own X profile; None for tweets/communities (those are narrative links)."""
    if not url or "/status/" in url or "/communities/" in url:
        return None
    m = re.match(r"https?://(?:www\.|mobile\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})(?:[/?#]|$)", url.strip())
    if not m:
        return None
    h = m.group(1)
    if h.lower() in {"i", "home", "search", "intent", "share", "hashtag", "explore"}:
        return None
    return h


def hours_since_ms(ms):
    if not ms:
        return None
    return max(0.0, (now() * 1000 - ms) / 3_600_000)


# --------------------------------------------------------------------------- discovery

def gt_pools(http, url, tag):
    data = http.get_json(url)
    out = []
    if not data:
        return out
    inc = {i["id"]: i.get("attributes", {}) for i in data.get("included", []) if "id" in i}
    for p in data.get("data", []):
        a = p.get("attributes", {})
        rel = p.get("relationships", {})
        net = (rel.get("network", {}).get("data") or {}).get("id") or p.get("id", "").split("_")[0]
        bt_id = (rel.get("base_token", {}).get("data") or {}).get("id", "")
        if "_" not in bt_id:
            continue
        addr = bt_id.split("_", 1)[1]
        tinfo = inc.get(bt_id, {})
        sym = tinfo.get("symbol") or a.get("name", "?").split(" / ")[0]
        if (sym or "").upper() in STABLE_OR_MAJOR:
            continue
        tx = a.get("transactions", {}) or {}
        created = a.get("pool_created_at")
        created_ms = None
        if created:
            try:
                created_ms = datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp() * 1000
            except ValueError:
                pass
        out.append({
            "chain": ds_chain_from_gt(net), "address": addr, "symbol": sym,
            "name": tinfo.get("name") or sym, "source": tag,
            "gt": {
                "liq": fnum(a.get("reserve_in_usd")),
                "mcap": fnum(a.get("market_cap_usd")) or fnum(a.get("fdv_usd")),
                "vol": {k: fnum(v) for k, v in (a.get("volume_usd") or {}).items()},
                "pc": {k: fnum(v) for k, v in (a.get("price_change_percentage") or {}).items()},
                "buyers_h1": int(fnum((tx.get("h1") or {}).get("buyers"))),
                "sellers_h1": int(fnum((tx.get("h1") or {}).get("sellers"))),
                "buys_h1": int(fnum((tx.get("h1") or {}).get("buys"))),
                "sells_h1": int(fnum((tx.get("h1") or {}).get("sells"))),
                "created_ms": created_ms,
                "pool": p.get("id"),
            },
        })
    return out


def discover(http, cfg, ctx, state):
    """Collect candidate tokens from all free feeds. Returns dict key -> seed."""
    seeds = {}

    def add(chain, addr, source, **extra):
        if not addr or not chain or not chain_allowed(chain, cfg):
            return
        k = token_key(chain, addr)
        s = seeds.setdefault(k, {"key": k, "chain": chain, "address": addr, "sources": set()})
        s["sources"].add(source)
        for ek, ev in extra.items():
            if ev is not None and ek not in s:
                s[ek] = ev

    base = "https://api.geckoterminal.com/api/v2/networks"
    watch = state["watch"]
    for page in range(1, int(cfg["gt_new_pool_pages"]) + 1):
        for r in gt_pools(http, f"{base}/new_pools?page={page}&include=base_token", "new"):
            add(r["chain"], r["address"], "new", symbol=r["symbol"], name=r["name"], gt=r["gt"])
            k = token_key(r["chain"], r["address"])
            if k not in watch and chain_allowed(r["chain"], cfg):
                watch[k] = [r["chain"], r["address"], r["symbol"], now(), 0, 0]
    trending_urls = [f"{base}/trending_pools?page=1&duration={d}&include=base_token" for d in ("5m", "1h")]
    trending_urls += [f"{base}/{n}/trending_pools?page=1&duration=1h&include=base_token"
                      for n in cfg.get("gt_trending_networks") or []]
    for url in trending_urls:
        for r in gt_pools(http, url, "trending"):
            add(r["chain"], r["address"], "trending", symbol=r["symbol"], name=r["name"], gt=r["gt"])
            ctx["gt_trending"].add(token_key(r["chain"], r["address"]))

    ds = "https://api.dexscreener.com"
    for path, tag in (("/token-profiles/latest/v1", "profile"), ("/token-boosts/latest/v1", "boost"),
                      ("/token-boosts/top/v1", "boost"), ("/community-takeovers/latest/v1", "cto")):
        items = http.get_json(ds + path) or []
        if isinstance(items, dict):
            items = items.get("data") or []
        for it in items:
            add(it.get("chainId"), it.get("tokenAddress"), tag)
            k = token_key(it.get("chainId", ""), it.get("tokenAddress", ""))
            if tag == "cto":
                ctx["cto"].add(k)
            elif tag == "profile":
                ctx["profile"].add(k)
            elif tag == "boost":
                ctx["boost"][k] = max(ctx["boost"].get(k, 0), int(fnum(it.get("totalAmount") or it.get("amount"))))
            if k not in watch and it.get("chainId") and chain_allowed(it["chainId"], cfg):
                watch[k] = [it["chainId"], it.get("tokenAddress"), None, now(), 0, 0]
    # Coins in the alerts list: keep scoring them for as long as they stay there.
    for a in state.get("alerts") or []:
        add(a["chain"], a["address"], "alert", symbol=a.get("symbol"))
    # Coins FOMO app traders bought in the last 6 hours, or on FOMO's trending board.
    t_now = now()
    for k, r in (state.get("fomo") or {}).items():
        if any(t_now - b[0] <= 6 * 3600 for b in r["buys"]) or fomo.stream_holders(r):
            add(r["chain"], r["address"], "fomo", symbol=r.get("symbol"))
            if k not in watch and chain_allowed(r["chain"], cfg):
                watch[k] = [r["chain"], r["address"], r.get("symbol"), t_now, 0, 0]
    rest = state.get("fomo_rest") or {}
    for k in {**(rest.get("trending") or {}), **(rest.get("graduated") or {})}:
        chain, addr = k.split(":", 1)
        add(chain, addr, "fomo")
    # Re-check launches we saw earlier: this is where early gems show up, hours after launch.
    budget = int(cfg.get("watch_rechecks_per_cycle", 900))
    for k in sorted(watch, key=lambda k: watch[k][4])[:budget]:
        if k not in seeds:
            add(watch[k][0], watch[k][1], "watch", symbol=watch[k][2])
    return seeds


def update_watch(state, seeds, pairs, tokens_by_key, cfg, fresh_keys=()):
    # fresh_keys also holds quiet viral candidates (own X account, liquidity, young): kept while alive.
    """Track re-check results; forget launches that died or got too old.
    fresh_keys: tiny new launches still alive for the 🌱 lane (bonding-curve coins have no DEX liquidity yet)."""
    watch, t = state["watch"], now()
    max_age = cfg["runner_max_age_hours"]
    for k, tok in tokens_by_key.items():  # follow every active coin so we can judge its staying power
        if k not in watch and tok["liq"] >= cfg["min_liquidity_usd"] and (tok.get("age_h") or 0) < max_age:
            watch[k] = [tok["chain"], tok["address"], tok["symbol"], t, t, 0]
    for k, w in list(watch.items()):
        if k not in seeds:
            continue
        w[4] = t
        tok = tokens_by_key.get(k)
        if not pairs.get(k) and not tok:
            w[5] += 1
        age_h = (t - w[3]) / 3600 if not tok or tok.get("age_h") is None else tok["age_h"]
        liq = tok["liq"] if tok else 0
        if k in fresh_keys and w[5] < 4:
            continue
        if w[5] >= 4 or age_h > max_age or (age_h > 6 and liq < 3000) or (age_h > 24 and liq < 10000):
            del watch[k]


# --------------------------------------------------------------------------- market data

def ds_market(http, seeds):
    """Fetch DexScreener pairs for all seeds, grouped per chain (30 per call)."""
    by_chain = {}
    for s in seeds.values():
        by_chain.setdefault(s["chain"], []).append(s["address"])
    pairs_by_key = {}
    for chain, addrs in by_chain.items():
        for i in range(0, len(addrs), 30):
            chunk = addrs[i:i + 30]
            data = http.get_json(f"https://api.dexscreener.com/tokens/v1/{chain}/{','.join(chunk)}")
            if not isinstance(data, list):
                continue
            wanted = {norm_addr(chain, a) for a in chunk}
            for p in data:
                b = norm_addr(chain, (p.get("baseToken") or {}).get("address"))
                if b in wanted:
                    pairs_by_key.setdefault(token_key(chain, b), []).append(p)
    return pairs_by_key


def gt_fallback(http, seeds, pairs, state, cfg, limit=4):
    """Watched-trader coins DexScreener does not index (e.g. Robinhood launchpad pools): GeckoTerminal pools."""
    done = 0
    for k, seed in seeds.items():
        if done >= limit or pairs.get(k) or seed.get("gt") or not tracked_candidate(state, k, cfg):
            continue
        done += 1
        net = DS_TO_GT.get(seed["chain"], seed["chain"])
        rows = gt_pools(http, f"https://api.geckoterminal.com/api/v2/networks/{net}/tokens/"
                              f"{seed['address']}/pools?page=1&include=base_token", "fomo")
        rows = [r for r in rows if norm_addr(seed["chain"], r["address"]) == norm_addr(seed["chain"], seed["address"])]
        if rows:
            best = max(rows, key=lambda r: r["gt"]["liq"])
            seed["gt"] = best["gt"]
            seed["symbol"] = seed.get("symbol") or best["symbol"]
            seed["name"] = seed.get("name") or best["name"]
    return done


def build_token(seed, pairs, ctx):
    """Merge DexScreener pairs (preferred) or GeckoTerminal pool data into one record."""
    t = {"key": seed["key"], "chain": seed["chain"], "address": seed["address"],
         "symbol": seed.get("symbol") or "?", "name": seed.get("name") or "",
         "sources": sorted(seed["sources"]), "socials": {}, "image": None}
    if pairs:
        pairs = sorted(pairs, key=lambda p: fnum((p.get("liquidity") or {}).get("usd")), reverse=True)
        main = pairs[0]
        bt = main.get("baseToken") or {}
        t["symbol"] = bt.get("symbol") or t["symbol"]
        t["name"] = bt.get("name") or t["name"]
        t["address"] = bt.get("address") or t["address"]
        t["url"] = main.get("url")
        t["dex"] = main.get("dexId")
        t["price"] = fnum(main.get("priceUsd"))
        t["liq"] = sum(fnum((p.get("liquidity") or {}).get("usd")) for p in pairs)
        t["mcap"] = fnum(main.get("marketCap")) or fnum(main.get("fdv"))
        t["vol"] = {k: sum(fnum((p.get("volume") or {}).get(k)) for p in pairs) for k in ("m5", "h1", "h6", "h24")}
        t["buys_h1"] = sum(int(fnum(((p.get("txns") or {}).get("h1") or {}).get("buys"))) for p in pairs)
        t["sells_h1"] = sum(int(fnum(((p.get("txns") or {}).get("h1") or {}).get("sells"))) for p in pairs)
        t["buys_m5"] = sum(int(fnum(((p.get("txns") or {}).get("m5") or {}).get("buys"))) for p in pairs)
        t["sells_m5"] = sum(int(fnum(((p.get("txns") or {}).get("m5") or {}).get("sells"))) for p in pairs)
        t["txns_h24"] = sum(int(fnum(((p.get("txns") or {}).get("h24") or {}).get("buys")))
                            + int(fnum(((p.get("txns") or {}).get("h24") or {}).get("sells"))) for p in pairs)
        t["pc"] = {k: fnum((main.get("priceChange") or {}).get(k)) for k in ("m5", "h1", "h6", "h24")}
        created = [p.get("pairCreatedAt") for p in pairs if p.get("pairCreatedAt")]
        t["created_ms"] = min(created) if created else None
        t["boost_active"] = max(int(fnum((p.get("boosts") or {}).get("active"))) for p in pairs)
        info = main.get("info") or {}
        t["profile_paid"] = bool(info)  # DexScreener shows socials only after the dev pays for "Enhanced Token Info"
        t["image"] = info.get("imageUrl")
        for s in info.get("socials") or []:
            typ = (s.get("type") or "").lower()
            if typ in ("twitter", "x"):
                t["socials"].setdefault("x", s.get("url"))
            elif typ == "telegram":
                t["socials"].setdefault("telegram", s.get("url"))
            elif typ and s.get("url"):
                t["socials"].setdefault(typ, s.get("url"))
        for w in info.get("websites") or []:
            if w.get("url"):
                t["socials"].setdefault("website", w["url"])
                break
    elif seed.get("gt"):
        g = seed["gt"]
        t.update({"price": None, "liq": g["liq"], "mcap": g["mcap"], "vol": g["vol"],
                  "buys_h1": g["buys_h1"], "sells_h1": g["sells_h1"], "buys_m5": 0, "sells_m5": 0,
                  "pc": g["pc"], "created_ms": g["created_ms"], "boost_active": 0, "dex": None,
                  "url": f"https://www.geckoterminal.com/{seed['chain']}/pools/{g['pool'].split('_', 1)[-1]}"})
    else:
        return None
    if seed.get("gt"):
        t["buyers_h1"] = seed["gt"].get("buyers_h1")
    t["age_h"] = hours_since_ms(t.get("created_ms"))
    t["curve"] = (t.get("dex") or "").replace("-", "").replace(".", "") in CURVE_DEXES \
        or (t["liq"] <= 0 and t["mcap"] > 0)
    t["trending"] = t["key"] in ctx["gt_trending"]
    t["cto"] = t["key"] in ctx["cto"]
    t["profile"] = t["key"] in ctx["profile"] or bool(t["socials"])
    t["profile_paid"] = t.get("profile_paid") or t["key"] in ctx["profile"]
    t["boosts"] = max(ctx["boost"].get(t["key"], 0), t.get("boost_active", 0))
    return t


def typical_hourly_volume(t):
    v = t["vol"]
    return max(v.get("h1", 0), v.get("h6", 0) / 6, v.get("h24", 0) / 24)


def prefilter(t, cfg, quiet_ok=False, tracked=False):
    """Cheap market filters before spending API calls on safety. Returns reason or None.
    quiet_ok: FOMO traders hold it, so low trading (accumulation before a run) is not a reason to skip.
    tracked: a watched trader just bought it, so the 👀 lane's own (lower) size minimums apply."""
    if tracked:
        cfg = {**cfg, "min_liquidity_usd": min(cfg["min_liquidity_usd"], cfg["tracked_min_liquidity_usd"]),
               "min_mcap_usd": min(cfg["min_mcap_usd"], cfg["tracked_min_mcap_usd"])}
    if (t["symbol"] or "").upper() in STABLE_OR_MAJOR:
        return "major/stable"
    if t["age_h"] is None:
        return "unknown age"
    if t["age_h"] > cfg["runner_max_age_hours"]:
        return "too old"
    if t["liq"] < cfg["min_liquidity_usd"]:
        return "low liquidity"
    if not (cfg["min_mcap_usd"] <= t["mcap"] <= cfg["max_mcap_usd"]):
        return "market cap out of range"
    if not quiet_ok and max(t["buys_h1"] + t["sells_h1"], (t.get("txns_h24") or 0) / 24) < cfg["min_txns_1h"]:
        return "few trades"
    if not quiet_ok and typical_hourly_volume(t) < cfg["min_volume_1h_usd"]:
        return "low volume"
    if t["pc"].get("h1", 0) < -50 or t["pc"].get("h6", 0) < -75:
        return "dumping"
    if t["liq"] > 0 and t["mcap"] / t["liq"] > 400:
        return "liquidity too thin for market cap"
    return None


# --------------------------------------------------------------------------- safety

def same_size_cluster_pct(pcts, tolerance=0.03, min_group=3):
    """Bundle footprint: >=3 wallets holding (almost) the same amount. Returns their total %."""
    vals = sorted([p for p in pcts if p >= 0.2], reverse=True)
    total, i = 0.0, 0
    while i < len(vals):
        j = i
        while j + 1 < len(vals) and abs(vals[j + 1] - vals[i]) <= vals[i] * tolerance:
            j += 1
        if j - i + 1 >= min_group:
            total += sum(vals[i:j + 1])
        i = j + 1
    return round(total, 2)


def safety_solana(http, t, cfg):
    rc = http.get_json(f"https://api.rugcheck.xyz/v1/tokens/{t['address']}/report", timeout=25)
    if not rc or "topHolders" not in rc:
        return None
    ka = rc.get("knownAccounts") or {}
    pool_accounts = set()
    lp_locked = []
    for m in rc.get("markets") or []:
        for f in ("liquidityA", "liquidityB", "liquidityAAccount", "liquidityBAccount"):
            v = m.get(f)
            if isinstance(v, dict):
                v = v.get("pubkey")
            if isinstance(v, str) and v:
                pool_accounts.add(v)
        lp = m.get("lp") or {}
        if lp.get("lpLockedPct") is not None:
            lp_locked.append((fnum(lp.get("lpLockedUSD")), fnum(lp.get("lpLockedPct"))))

    def is_pool(h):
        for a in (h.get("address"), h.get("owner")):
            if a in pool_accounts or (ka.get(a) or {}).get("type") in ("AMM", "LOCKER"):
                return True
        return False

    holders = [h for h in rc.get("topHolders") or [] if not is_pool(h)]
    pcts = [fnum(h.get("pct")) for h in holders]
    supply = fnum((rc.get("token") or {}).get("supply"))
    creator_pct = fnum(rc.get("creatorBalance")) / supply * 100 if supply else 0.0
    insider_pct = sum(fnum(h.get("pct")) for h in holders if h.get("insider"))
    networks = rc.get("insiderNetworks") or []
    net_pct = 0.0
    for n in networks:
        net_pct = max(net_pct, fnum(n.get("tokenAmount")) / supply * 100 if supply else 0.0)
    risks = rc.get("risks") or []
    m = {
        "top10_pct": round(sum(sorted(pcts, reverse=True)[:10]), 2),
        "max_holder_pct": round(max(pcts) if pcts else 0, 2),
        "creator_pct": round(creator_pct, 2),
        "insider_pct": round(max(insider_pct, net_pct), 2),
        "insider_networks": int(fnum(rc.get("graphInsidersDetected"))) or len(networks),
        "cluster_pct": same_size_cluster_pct(pcts),
        "holders": int(fnum(rc.get("totalHolders"))),
        "mint_authority": bool(rc.get("mintAuthority")),
        "freeze_authority": bool(rc.get("freezeAuthority")),
        "transfer_fee_pct": fnum((rc.get("transferFee") or {}).get("pct")),
        "lp_locked_pct": round(max(lp_locked, default=(0, -1))[1], 1) if lp_locked else None,
        "rugged": bool(rc.get("rugged")),
        "rugcheck_score": int(fnum(rc.get("score_normalised"))),
        "risks": [{"name": r.get("name"), "level": r.get("level")} for r in risks][:12],
        "launchpad": ((rc.get("launchpad") or {}).get("name")),
        "source": "RugCheck",
    }
    # Bundle check (best effort - service is often down)
    tb = http.get_json(f"https://trench.bot/api/bundle/bundle_advanced/{t['address']}", timeout=15, retries=0)
    if isinstance(tb, dict):
        held = fnum(tb.get("total_holding_percentage"), None) if tb.get("total_holding_percentage") is not None else None
        if held is not None:
            m["bundle_pct"] = round(held, 2)
            m["bundles"] = int(fnum(tb.get("total_bundles")))
    return m


def safety_goplus(http, t, cfg):
    cid = GOPLUS_CHAIN.get(t["chain"])
    if not cid:
        return None
    addr = norm_addr(t["chain"], t["address"])
    data = http.get_json(f"https://api.gopluslabs.io/api/v1/token_security/{cid}?contract_addresses={addr}", timeout=25)
    res = (data or {}).get("result") or {}
    r = res.get(addr) or (next(iter(res.values())) if res else None)
    if not r:
        return None
    pools = set()
    for d in r.get("dex") or []:
        for f in ("pair", "pool_manager"):
            if d.get(f):
                pools.add(norm_addr(t["chain"], d[f]))
    holders, contract_pct = [], 0.0
    for h in r.get("holders") or []:
        a = norm_addr(t["chain"], h.get("address"))
        if a in DEAD_ADDRESSES or a in pools or str(h.get("is_locked")) == "1":
            continue
        if str(h.get("is_contract")) == "1":  # pools, lockers, vesting, launchpad curves
            contract_pct += fnum(h.get("percent")) * 100
            continue
        tag = (h.get("tag") or "").lower()
        if any(w in tag for w in ("lock", "pool", "pair", "burn", "dead")):
            continue
        holders.append(fnum(h.get("percent")) * 100)
    # GoPlus sometimes lists one wallet with ~100% next to other holders (impossible) -> bad data
    suspect = sum(holders) > 100.5 and any(p >= 95 for p in holders)
    if suspect:
        holders = [p for p in holders if p < 95]
    lp_safe = 0.0
    for h in r.get("lp_holders") or []:
        a = norm_addr(t["chain"], h.get("address"))
        if a in DEAD_ADDRESSES or str(h.get("is_locked")) == "1" or "lock" in (h.get("tag") or "").lower():
            lp_safe += fnum(h.get("percent")) * 100
    dex_types = {(d.get("liquidity_type") or "").lower() for d in r.get("dex") or []}
    launchpad = (r.get("launchpad_token") or {})
    owner = norm_addr(t["chain"], r.get("owner_address") or "")
    renounced = owner in ("", *DEAD_ADDRESSES)
    flag = lambda k: str(r.get(k, "0")) == "1"
    return {
        "top10_pct": round(sum(sorted(holders, reverse=True)[:10]), 2),
        "max_holder_pct": round(max(holders) if holders else 0, 2),
        "creator_pct": round(fnum(r.get("creator_percent")) * 100, 2),
        "owner_pct": round(fnum(r.get("owner_percent")) * 100, 2),
        "cluster_pct": same_size_cluster_pct(holders),
        "insider_pct": 0.0,
        "contract_pct": round(contract_pct, 1),
        "holder_data_suspect": suspect,
        "holders": int(fnum(r.get("holder_count"))),
        "honeypot": flag("is_honeypot") or flag("cannot_buy") or flag("cannot_sell_all"),
        "buy_tax_pct": round(fnum(r.get("buy_tax")) * 100, 1),
        "sell_tax_pct": round(fnum(r.get("sell_tax")) * 100, 1),
        "mintable": flag("is_mintable") and not renounced,
        "owner_can_change_balance": flag("owner_change_balance"),
        "hidden_owner": flag("hidden_owner"),
        "take_back_ownership": flag("can_take_back_ownership"),
        "selfdestruct": flag("selfdestruct"),
        "pausable": flag("transfer_pausable") and not renounced,
        "blacklist": flag("is_blacklisted") and not renounced,
        "tax_modifiable": flag("slippage_modifiable") and not renounced,
        "proxy": flag("is_proxy"),
        "open_source": flag("is_open_source"),
        "honeypot_same_creator": flag("honeypot_with_same_creator"),
        "renounced": renounced,
        "lp_locked_pct": round(lp_safe, 1),
        "lp_v2_only": bool(dex_types) and all("v2" in d or d == "" for d in dex_types),
        "launchpad": launchpad.get("launchpad_name") if str(launchpad.get("is_launchpad_token")) == "1" else None,
        "source": "GoPlus",
    }


def judge_safety(m, t, cfg):
    """Turn safety metrics into hard rejects, warnings and a score penalty."""
    rejects, warns, penalty = [], [], 0
    if m is None:
        return {"verified": False, "rejects": [], "warnings": ["Safety not checked (chain or API unavailable)"], "penalty": 0}
    if m.get("honeypot"):
        rejects.append("Honeypot: you may not be able to sell")
    if m.get("rugged"):
        rejects.append("RugCheck marks it as rugged")
    tax = max(m.get("buy_tax_pct", 0), m.get("sell_tax_pct", 0), m.get("transfer_fee_pct", 0))
    if tax > cfg["max_tax_pct"]:
        rejects.append(f"Tax {tax:.0f}%")
    elif tax > 3:
        warns.append(f"Tax {tax:.0f}%"); penalty += 4
    if m.get("mint_authority"):
        rejects.append("Mint authority active (dev can print tokens)")
    if m.get("freeze_authority"):
        rejects.append("Freeze authority active (dev can freeze wallets)")
    for k, txt in (("mintable", "Owner can mint"), ("owner_can_change_balance", "Owner can change balances"),
                   ("hidden_owner", "Hidden owner"), ("take_back_ownership", "Ownership can be reclaimed"),
                   ("selfdestruct", "Self-destruct in contract"), ("honeypot_same_creator", "Creator made honeypots before")):
        if m.get(k):
            rejects.append(txt)
    for k, txt, p in (("pausable", "Trading can be paused", 8), ("blacklist", "Blacklist function", 5),
                      ("tax_modifiable", "Tax can be changed", 8), ("proxy", "Upgradeable proxy contract", 6)):
        if m.get(k):
            warns.append(txt); penalty += p
    if m.get("source") == "GoPlus" and not m.get("open_source", True):
        rejects.append("Contract source not verified")
    if m.get("lp_v2_only") and not m.get("launchpad") and m.get("lp_locked_pct", 100) < 50:
        rejects.append(f"Liquidity not locked/burned ({m.get('lp_locked_pct', 0):.0f}% safe)")
    if m.get("source") == "RugCheck" and m.get("lp_locked_pct") is not None and 0 <= m["lp_locked_pct"] < 50 \
            and not m.get("launchpad"):
        warns.append(f"Only {m['lp_locked_pct']:.0f}% of liquidity locked/burned"); penalty += 10

    if m.get("holder_data_suspect"):
        warns.append("Holder data inconsistent - check bubblemap yourself"); penalty += 10
    top10, single = m.get("top10_pct", 0), m.get("max_holder_pct", 0)
    if top10 > cfg["max_top10_pct"]:
        rejects.append(f"Top 10 wallets hold {top10:.0f}%")
    elif top10 > 25:
        warns.append(f"Top 10 wallets hold {top10:.0f}%"); penalty += 6
    if single > cfg["max_single_holder_pct"]:
        rejects.append(f"One wallet holds {single:.0f}%")
    creator = max(m.get("creator_pct", 0), m.get("owner_pct", 0))
    if creator > cfg["max_creator_pct"]:
        rejects.append(f"Dev holds {creator:.0f}%")
    elif creator > 3:
        warns.append(f"Dev holds {creator:.1f}%"); penalty += 5
    ins = m.get("insider_pct", 0)
    if ins > cfg["max_insider_pct"]:
        rejects.append(f"Insider cluster holds {ins:.0f}% (bubblemap)")
    elif ins > 8:
        warns.append(f"Linked insider wallets hold {ins:.0f}%"); penalty += 8
    elif m.get("insider_networks", 0) >= 2 and ins >= 3:
        warns.append(f"Linked insider wallets hold {ins:.0f}%"); penalty += 3
    bundle = m.get("bundle_pct")
    if bundle is not None:
        if bundle > cfg["max_bundle_pct"]:
            rejects.append(f"Bundled wallets still hold {bundle:.0f}%")
        elif bundle > 8:
            warns.append(f"Bundles hold {bundle:.0f}%"); penalty += 8
    cl = m.get("cluster_pct", 0)
    if cl > cfg["max_bundle_pct"]:
        rejects.append(f"Same-size wallet cluster holds {cl:.0f}% (likely bundle)")
    elif cl > 8:
        warns.append(f"Same-size wallets hold {cl:.0f}% (possible bundle)"); penalty += 6
    for r in m.get("risks") or []:
        name = r.get("name") or ""
        low = name.lower()
        if "lp unlocked" in low:
            if m.get("launchpad") or (m.get("lp_locked_pct") or 0) >= 50:
                warns.append(f"RugCheck: {name}"); penalty += 6
            else:
                rejects.append(f"RugCheck: {name}")
        elif r.get("level") == "danger" and not any(x in low for x in ("low liquidity", "top 10", "single holder", "mint", "freeze")):
            rejects.append(f"{m.get('source') or 'RugCheck'}: {name}")
        elif r.get("level") == "danger" and m.get("source") == "Elysium on-chain":
            rejects.append(f"Elysium on-chain: {name}")  # own checks: every danger is a hard reject
        elif r.get("level") == "warn" and "copycat" in name.lower():
            warns.append("Copycat ticker"); penalty += 6
    return {"verified": True, "rejects": rejects, "warnings": warns, "penalty": penalty}


# --------------------------------------------------------------------------- social

def x_profile(http, state, handle, budget=None, pool=None):
    """X account followers/tweets/age via fxtwitter (cached 6h). Every fetch is also kept in x_hist (8 days),
    so follower growth can be measured. With budget/pool: an uncached lookup costs one unit of budget[pool]."""
    if not handle:
        return None
    hk = handle.lower()
    c = state["x_cache"].get(hk)
    if c and now() - c["ts"] < 6 * 3600:
        return c["data"]
    if budget is not None:
        if budget.get(pool, 0) <= 0:
            return c["data"] if c else None
        budget[pool] -= 1
    d = http.get_json(f"https://api.fxtwitter.com/{handle}", timeout=15, retries=0)
    u = (d or {}).get("user")
    data = None
    if u:
        age_days = None
        try:
            joined = datetime.strptime(u.get("joined", ""), "%a %b %d %H:%M:%S %z %Y")
            age_days = round((datetime.now(timezone.utc) - joined).total_seconds() / 86400, 2)
        except ValueError:
            pass
        data = {"followers": int(fnum(u.get("followers"))), "tweets": int(fnum(u.get("tweets"))),
                "age_days": age_days}
        hist = state.setdefault("x_hist", {}).setdefault(hk, [])
        hist.append([round(now()), data["followers"]])
        del hist[:-40]
    state["x_cache"][hk] = {"ts": now(), "data": data}
    return data


def x_growth(state, handle, followers, hours=24):
    """Follower growth over about the last `hours` (None until GemRadar has watched the account 12h+)."""
    pts = (state.get("x_hist") or {}).get((handle or "").lower()) or []
    target = now() - hours * 3600
    old = next((p for p in pts if p[0] >= target - 6 * 3600), None)
    if not old or now() - old[0] < 12 * 3600 or not old[1]:
        return None
    return {"pct": (followers - old[1]) / old[1] * 100, "added": followers - old[1],
            "hours": (now() - old[0]) / 3600}


def biz_corpus(http, ctx):
    if now() - ctx.get("biz_ts", 0) < 300:
        return ctx.get("biz", "")
    pages = http.get_json("https://a.4cdn.org/biz/catalog.json", timeout=20, retries=0) or []
    parts = []
    for page in pages:
        for th in page.get("threads", []):
            parts.append(th.get("sub") or "")
            parts.append(th.get("com") or "")
            for r in th.get("last_replies") or []:
                parts.append(r.get("com") or "")
    ctx["biz"] = re.sub(r"<[^>]+>", " ", " ".join(parts)).lower()
    ctx["biz_ts"] = now()
    return ctx["biz"]


COMMON_WORDS = {"the", "cat", "dog", "ai", "sol", "eth", "moon", "pump", "coin", "token", "meme", "real",
                "frog", "pepe", "trump", "usa", "one", "god", "cto", "buy", "sell", "dev", "gm", "lol"}


def biz_mentions(corpus, t):
    if not corpus:
        return 0
    n = corpus.count(t["address"].lower()) * 3
    sym = (t["symbol"] or "").lower()
    if len(sym) >= 3:
        n += len(re.findall(r"\$" + re.escape(sym) + r"\b", corpus))
        if sym not in COMMON_WORDS and len(sym) >= 4:
            n += len(re.findall(r"\b" + re.escape(sym) + r"\b", corpus)) // 2
    return n


def coingecko_trending(http, ctx):
    if now() - ctx.get("cg_ts", 0) < 900:
        return ctx.get("cg", set())
    d = http.get_json("https://api.coingecko.com/api/v3/search/trending", timeout=20, retries=0) or {}
    ctx["cg"] = {(c.get("item") or {}).get("symbol", "").upper() for c in d.get("coins", [])}
    ctx["cg_ts"] = now()
    return ctx["cg"]


# --------------------------------------------------------------------------- scoring

def record_history(state, t, holders):
    """One market snapshot per ~10 minutes for every active coin (keeps 24h)."""
    h = state["history"].setdefault(t["key"], {"first": now(), "peak": 0, "peak_ts": now(),
                                               "trend_hits": 0, "snaps": []})
    if t["mcap"] > h["peak"]:
        h["peak"], h["peak_ts"] = t["mcap"], now()
    snaps = h["snaps"]
    if snaps and now() - snaps[-1][0] < 600:
        if holders and not snaps[-1][5]:
            snaps[-1][5] = holders
        return h
    if t.get("trending"):
        h["trend_hits"] += 1
    snaps.append([now(), round(t["mcap"]), round(t["liq"]), round(t["vol"].get("h1", 0)), t["buys_h1"], holders or 0])
    del snaps[:-144]
    return h


def snap_ago(hist, hours):
    """Oldest snapshot that is at most `hours` old (None if history is shorter than half of that)."""
    if not hist or not hist["snaps"]:
        return None
    target = now() - hours * 3600
    best = None
    for s in hist["snaps"]:
        if s[0] >= target:
            best = s
            break
    if best is None or now() - best[0] < hours * 3600 * 0.5:
        return None
    return best


def holder_growth_per_hour(hist, holders):
    if not hist or not holders:
        return None
    for s in hist["snaps"]:
        dt = (now() - s[0]) / 3600
        if s[5] and dt >= 0.25:
            return (holders - s[5]) / dt
    return None


def staying_power(t, hist, holders, cfg):
    """Has this coin survived and is it still alive? Returns points (0-25), alert gates, reasons."""
    gates, why, pts = [], [], 0.0
    age = t["age_h"] or 0
    observed = (now() - hist["first"]) / 3600 if hist else 0
    peak = max(hist["peak"] if hist else 0, t["mcap"])
    drawdown = (1 - t["mcap"] / peak) * 100 if peak else 0
    vol = t["vol"]
    pace_h1 = vol.get("h1", 0) / max(vol.get("h6", 0) / 6, 1)
    s3 = snap_ago(hist, 3)
    s6 = snap_ago(hist, 6)

    def gate(ok, text):
        gates.append({"ok": bool(ok), "text": text})

    gate(age >= cfg["min_alert_age_hours"], f"Survived {fmt_age(age)} (needs {cfg['min_alert_age_hours']}h+)")
    gate(observed >= cfg["min_observed_hours"] and hist and len(hist["snaps"]) >= 6,
         f"Watched by GemRadar for {observed:.1f}h (needs {cfg['min_observed_hours']}h+)")
    gate(drawdown <= cfg["max_drawdown_pct"], f"{drawdown:.0f}% below its peak (max {cfg['max_drawdown_pct']}%)")
    gate(pace_h1 >= 0.5, f"Trading still active: last hour = {pace_h1:.1f}x the 6h average")
    pc1, pc6 = t["pc"].get("h1", 0), t["pc"].get("h6", 0)
    gate(pc1 <= cfg["max_runup_1h_pct"] and pc6 <= cfg["max_runup_6h_pct"],
         f"Not spiking: 1h {pc1:+.0f}%, 6h {pc6:+.0f}% (max +{cfg['max_runup_1h_pct']}% / +{cfg['max_runup_6h_pct']}%)")
    if s3:
        liq_ratio = t["liq"] / max(s3[2], 1)
        gate(liq_ratio >= 0.75, f"Liquidity {(liq_ratio - 1) * 100:+.0f}% in 3h")
        mc_ratio = t["mcap"] / max(s3[1], 1)
        gate(mc_ratio >= 0.7, f"Market cap {(mc_ratio - 1) * 100:+.0f}% in 3h")
        if s3[5] and holders:
            hg = (holders - s3[5]) / s3[5] * 100
            gate(hg >= -1, f"Holders {hg:+.0f}% in 3h")
    growth = holder_growth_per_hour(hist, holders)
    if growth is not None and t["buys_h1"] and growth > max(t["buys_h1"], 50) * 1.2:
        gate(False, f"Holders grow faster than buys (+{growth:.0f}/h vs {t['buys_h1']} buys): bot/airdrop wallets")

    # points
    pts += 6 * logscale(max(age, 1), 6, 168)
    pts += 5 * clamp(1 - drawdown / 50)
    if s6:
        r = t["mcap"] / max(s6[1], 1)
        pts += 4 * clamp((r - 0.7) / 0.6)
        if r >= 1.2:
            why.append(f"market cap {(r - 1) * 100:+.0f}% in 6h")
    if s3 and s3[5] and holders:
        hg = (holders - s3[5]) / s3[5]
        pts += 5 * clamp(hg / 0.15)
        if hg >= 0.05:
            why.append(f"holders {hg * 100:+.0f}% in 3h")
    if s3:
        pts += 3 * clamp((t["liq"] / max(s3[2], 1) - 0.8) / 0.4)
    h6, h24 = vol.get("h6", 0), vol.get("h24", 0)
    if h24 > 0 and 0.6 <= h6 / max(h24 / 4, 1) <= 3:
        pts += 2  # steady trading, not a single spike
    if age >= 24 and drawdown <= 30:
        why.append(f"holding up after {fmt_age(age)}")
    return round(clamp(pts, 0, 25), 1), gates, why


def buzz_meter(t, hist, social, holders):
    """0-100: how much lasting buying interest there is right now (on-chain + social)."""
    f = 0.0
    vol = t["vol"]
    pace = vol.get("h1", 0) / max(vol.get("h6", 0) / 6, 1)
    f += 20 * clamp((pace - 0.8) / 1.7)                                    # volume accelerating
    ratio = t["buys_h1"] / max(t["sells_h1"], 1)
    f += 15 * clamp((ratio - 1) / 1.0) if ratio <= 4 else 5                # more buyers than sellers
    f += 15 * logscale(max(hist["trend_hits"], 1), 1, 30) if hist else 0  # keeps showing up in trending
    growth = holder_growth_per_hour(hist, holders)
    if growth is not None:
        f += 15 * logscale(max(growth, 1), 5, 300)                         # new holders keep coming
    if social.get("cg_trending"):
        f += 10
    f += 5 * min(social.get("biz") or 0, 3) / 3
    if t.get("boosts"):
        f += 5
    if t.get("cto"):
        f += 5
    xp = social.get("x")
    if xp:
        f += 10 * logscale(xp["followers"], 500, 50_000)
    return round(clamp(f, 0, 100))


def fast_lane_gates(t, hist, holders, fs, gates, cfg):
    """Young coin with real FOMO-app hype: skip the 6h wait, keep every safety check."""
    if not cfg.get("fomo_fast_lane") or not fs:
        return None
    out = []
    hot = fs["buyers_2h"] >= cfg["fomo_fast_min_buyers"] or ((fs["rank"] or 999) <= 20 and fs["buyers_6h"] >= 2)
    out.append({"ok": hot, "text": f"{fs['buyers_2h']} FOMO traders bought in 2h (needs {cfg['fomo_fast_min_buyers']}+)"
                + (f", #{fs['rank']} on FOMO trending" if fs["rank"] else "")})
    out.append({"ok": (t["age_h"] or 0) >= 0.33, "text": f"Age {fmt_age(t['age_h'])} (needs 20m+)"})
    out.append({"ok": fs["sellers_6h"] <= fs["buyers_6h"],
                "text": f"FOMO buyers {fs['buyers_6h']} vs sellers {fs['sellers_6h']}"})
    for g in gates:  # keep the crash and bot-holder checks from staying power
        if "below its peak" in g["text"] or "faster than buys" in g["text"]:
            out.append(g)
    return out


def smart_lane_gates(t, hist, holders, fs, gates, cfg):
    """FOMO traders (ideally top ones) already hold it and it hasn't run yet: alert before the move."""
    if not cfg.get("smart_money_lane") or not fs:
        return None
    held, good, good_recent = fs["named_holders"], len(fs["good_holders"]), len(fs["good_recent"])
    min_top = cfg["smart_min_top_traders"]
    names = ", ".join(fs["good_holders"][:3])
    out = [{"ok": good >= min_top and (held >= cfg["smart_min_holders"] or good >= 2),
            "text": f"{good} top FOMO trader(s) hold it{' (' + names + ')' if names else ''}, {held} FOMO holders "
                    f"(needs {min_top}+ top trader and {cfg['smart_min_holders']}+ holders)"}]
    buy, sell = fs["fresh_buyers"], fs["fresh_sellers"]
    need = cfg["smart_min_fresh_buyers"]
    out.append({"ok": buy > sell and (buy >= need or good_recent >= 1),
                "text": f"Fresh FOMO buying: {buy} bought vs {sell} sold in 24h, {good_recent} top trader(s) "
                        f"bought in 48h"})
    spotted = fs.get("spotted_mcap")
    if spotted:
        rise = t["mcap"] / max(spotted, 1)
        out.append({"ok": rise <= cfg["smart_max_rise_since_spotted"],
                    "text": f"Not too late: FOMO traders spotted it at {fmt_usd(spotted)}, now {rise:.1f}x "
                            f"(max {cfg['smart_max_rise_since_spotted']}x)"})
    run6 = t["pc"].get("h6", 0)
    out.append({"ok": run6 < cfg["smart_max_runup_6h_pct"] and t["pc"].get("h1", 0) < 60,
                "text": f"Not run up yet: 6h {run6:+.0f}% (max +{cfg['smart_max_runup_6h_pct']}%)"})
    age = t["age_h"] or 0
    out.append({"ok": 1 <= age <= cfg["smart_max_age_hours"],
                "text": f"Age {fmt_age(age)} (1h to {cfg['smart_max_age_hours'] // 24}d)"})
    out.append({"ok": t["mcap"] <= cfg["smart_max_mcap_usd"],
                "text": f"Market cap {fmt_usd(t['mcap'])} (max {fmt_usd(cfg['smart_max_mcap_usd'])})"})
    for g in gates:  # not dumping now (3h), liquidity and bot-holder checks; an old launch peak does not matter
        if any(w in g["text"] for w in ("Market cap", "faster than buys", "Liquidity")):
            out.append(g)
    return out


def tracked_candidate(state, key, cfg):
    if not cfg.get("tracked_lane"):
        return None
    return fomo.tracked_signal(state, key, cfg["tracked_traders"], now=now(),
                               max_age_hours=cfg["tracked_max_signal_hours"])


def tracked_lane_gates(t, safety, gates, state, cfg):
    """Watched traders accelerate checking, but never bypass verified contract safety."""
    signal = tracked_candidate(state, t["key"], cfg)
    if not signal:
        return None, None
    quotes = state.setdefault("tracked_quotes", {})
    quote_key = f"{t['key']}:{signal['trader']}:{signal['buy_ts']}"
    quote = quotes.setdefault(quote_key, {"ts": now(), "mcap": t["mcap"], "liq": t["liq"], "peak": t["mcap"]})
    quote["peak"] = max(quote["peak"], t["mcap"])
    signal = {**signal, "observed_ts": quote["ts"], "observed_mcap": quote["mcap"]}
    m = safety or {}
    out = []

    def gate(ok, text):
        out.append({"ok": bool(ok), "text": text})

    caught_up = wallet_watch.coverage(state, signal["trader"], cfg, now=now()) if t["chain"] == "solana" else None
    if caught_up is not None:
        gate(caught_up, "Direct wallet history is caught up and recently checked")
    evm_caught_up = evm_watch.coverage(state, signal["trader"], t["chain"], cfg, now=now())
    if evm_caught_up is not None:
        gate(evm_caught_up, f"Direct {t['chain']} wallet history is caught up and recently checked")
    watched = (now() - quote["ts"]) / 60
    gate(watched >= cfg["tracked_min_observed_minutes"],
         f"Watched after {signal['trader']} buy for {watched:.1f}m (needs {cfg['tracked_min_observed_minutes']}m)")
    gate(t["age_h"] is not None and t["age_h"] * 60 >= cfg["tracked_min_age_minutes"],
         f"Coin age {fmt_age(t['age_h'])} (needs {cfg['tracked_min_age_minutes']}m+)")
    gate(cfg["tracked_min_mcap_usd"] <= t["mcap"] <= cfg["tracked_max_mcap_usd"],
         f"Tracked call market cap {fmt_usd(cfg['tracked_min_mcap_usd'])}-{fmt_usd(cfg['tracked_max_mcap_usd'])}")
    gate(t["liq"] >= cfg["tracked_min_liquidity_usd"],
         f"Tracked call liquidity {fmt_usd(cfg['tracked_min_liquidity_usd'])}+")
    gate(m.get("holders", 0) >= 100 and not m.get("holder_data_suspect"), "100+ holders with consistent data")
    gate(m.get("top10_pct", 100) <= 30 and m.get("max_holder_pct", 100) <= 8
         and max(m.get("creator_pct", 100), m.get("owner_pct", 0)) <= 5
         and m.get("cluster_pct", 100) <= 12, "Tracked call wallet concentration within limits")
    gate(signal["other_buyers"] >= 1 or (t.get("buyers_h1") or 0) >= 25,
         f"Supporting demand: {signal['other_buyers']} other FOMO buyers or 25+ distinct hourly buyers")
    gate(t["buys_h1"] >= 40 and t["buys_h1"] >= 1.2 * max(t["sells_h1"], 1)
         and t["vol"].get("h1", 0) >= cfg["min_volume_1h_usd"], "Active trading with buys ahead of sells")
    rise = t["mcap"] / max(quote["mcap"], 1)
    gate(rise <= cfg["tracked_max_rise"] and -10 <= t["pc"].get("m5", 0) <= 40,
         f"Not chasing: {rise:.2f}x first observed market cap (max {cfg['tracked_max_rise']}x), 5m -10% to +40%")
    dd = (1 - t["mcap"] / max(quote["peak"], 1)) * 100
    gate(dd <= 25 and t["liq"] >= quote["liq"] * 0.85, "Holding up: drawdown <=25%, liquidity loss <=15%")
    out.extend(g for g in gates if "faster than buys" in g["text"])
    return out, signal


DS_TO_GT = {v: k for k, v in GT_TO_DS.items()}


def gt_info(http, state, t, budget, pool="gt_info"):
    """GeckoTerminal project info (website, X, trust score, CoinGecko listing, ...). Cached 24h, few calls/cycle."""
    cache = state.setdefault("gt_info", {})
    c = cache.get(t["key"])
    if c and now() - c["ts"] < 86400:
        return c["data"]
    if budget.get(pool, 0) <= 0:
        return c["data"] if c else None
    budget[pool] -= 1
    net = DS_TO_GT.get(t["chain"], t["chain"])
    d = http.get_json(f"https://api.geckoterminal.com/api/v2/networks/{net}/tokens/{t['address']}/info")
    a = ((d or {}).get("data") or {}).get("attributes")
    data = None
    if a:
        data = {"websites": a.get("websites") or [], "twitter": a.get("twitter_handle"),
                "telegram": a.get("telegram_handle"), "coingecko": a.get("coingecko_coin_id"),
                "gt_score": round(fnum(a.get("gt_score"))), "verified": bool(a.get("gt_verified")),
                "categories": a.get("categories") or [], "description": (a.get("description") or "")[:400],
                "launchpad": bool(a.get("launchpad_details"))}
    cache[t["key"]] = {"ts": now(), "data": data}
    return data


def project_quality(t, gt, xp, cfg):
    """0-14: how much this looks like a real project (team, product, tech or new-chain theme)."""
    q, why = 0.0, []
    gt = gt or {}
    if gt.get("websites") or t["socials"].get("website"):
        q += 1; why.append("website")
    if xp:
        q += 1
        f = xp.get("followers") or 0
        q += 2 if f >= 10_000 else 1 if f >= 1_000 else 0
        older = (xp.get("age_days") or 0) - (t["age_h"] or 0) / 24
        if older >= 3:
            q += 2; why.append(f"X {f:,} followers, made {older:.0f}d before the coin")
        else:
            why.append(f"X {f:,} followers")
    if gt.get("telegram") or t["socials"].get("telegram"):
        q += 0.5
    score = gt.get("gt_score") or 0
    q += 2 if score >= 80 else 1 if score >= 60 else 0
    if score:
        why.append(f"GeckoTerminal score {score}")
    if gt.get("verified"):
        q += 0.5
    if gt.get("coingecko"):
        q += 1; why.append("on CoinGecko")
    text = " ".join([t.get("name") or "", t.get("symbol") or "", gt.get("description") or "",
                     " ".join(gt.get("categories") or []), " ".join(gt.get("websites") or [])]).lower()
    words = set(re.findall(r"[a-z0-9]+", text))
    hits = [k for k in cfg["tech_keywords"] if (k in words if len(k) <= 3 else k in text)]
    if hits:
        q += 2; why.append(f"tech theme ({', '.join(hits[:3])})")
    if t["chain"] in cfg["new_chains"]:
        q += 2; why.append(f"new chain ({t['chain']})")
    return round(q, 1), why


def base_gates(t, hist, cfg):
    """Coin is forming a base and recovering, not dumping right now (an early launch peak is fine)."""
    out = []
    snaps = [s for s in (hist or {}).get("snaps", []) if now() - s[0] <= 24 * 3600]
    if len(snaps) < 6 or now() - snaps[0][0] < 3 * 3600:
        return [{"ok": False, "text": "Watched for 3h+ to judge its base"}]
    low = min(s[1] for s in snaps if s[1]) if any(s[1] for s in snaps) else t["mcap"]
    rec = (t["mcap"] / max(low, 1) - 1) * 100
    out.append({"ok": rec >= cfg["project_min_recovery_pct"],
                "text": f"Recovering: {rec:+.0f}% from its 24h low {fmt_usd(low)} (needs +{cfg['project_min_recovery_pct']}%)"})
    return out


def project_lane_gates(t, hist, holders, fs, gates, gt, xp, cfg):
    """Real project + some FOMO holders + low cap + base forming, before the spike."""
    if not cfg.get("project_lane") or gt is None:
        return None, 0, []
    quality, qwhy = project_quality(t, gt, xp, cfg)
    out = [{"ok": quality >= cfg["project_min_quality"],
            "text": f"Real project {quality:.0f}/14 (needs {cfg['project_min_quality']}+): {', '.join(qwhy[:4]) or 'no info'}"}]
    held = (fs or {}).get("named_holders", 0)
    buy, sell = (fs or {}).get("fresh_buyers", 0), (fs or {}).get("fresh_sellers", 0)
    out.append({"ok": held >= cfg["project_min_fomo_holders"] and buy >= sell,
                "text": f"{held} FOMO holder(s), {buy} bought vs {sell} sold in 24h "
                        f"(needs {cfg['project_min_fomo_holders']}+ holder, not more sellers)"})
    out.append({"ok": t["mcap"] <= cfg["project_max_mcap_usd"],
                "text": f"Market cap {fmt_usd(t['mcap'])} (max {fmt_usd(cfg['project_max_mcap_usd'])})"})
    age = t["age_h"] or 0
    out.append({"ok": 3 <= age <= cfg["runner_max_age_hours"], "text": f"Age {fmt_age(age)} (3h to 30d)"})
    pc1, pc6 = t["pc"].get("h1", 0), t["pc"].get("h6", 0)
    out.append({"ok": pc1 < 60 and pc6 < 100, "text": f"Before the spike: 1h {pc1:+.0f}%, 6h {pc6:+.0f}% (max +60% / +100%)"})
    out += base_gates(t, hist, cfg)
    for g in gates:
        if any(w in g["text"] for w in ("Market cap", "faster than buys", "Liquidity")):
            out.append(g)
    return out, quality, qwhy


def early_lane_gates(t, hist, holders, safety_m, gates, quality, cfg):
    """A 1-6h old coin that is clearly a real project with real, organic demand: alert before it is 6h old.
    Garbage launches (no project, bots, whales, thin liquidity, pump-and-dump candles) can't pass."""
    if not cfg.get("early_lane") or quality is None:
        return None
    m = safety_m or {}
    age = t["age_h"] or 0
    out = [{"ok": cfg["early_min_age_hours"] <= age <= cfg["early_max_age_hours"],
            "text": f"Age {fmt_age(age)} ({cfg['early_min_age_hours']}h to {cfg['early_max_age_hours']}h)"},
           {"ok": quality >= cfg["early_min_quality"],
            "text": f"Real project {quality:.0f}/14 (needs {cfg['early_min_quality']}+)"}]
    top10, dev = m.get("top10_pct", 100), max(m.get("creator_pct", 0), m.get("owner_pct", 0))
    clusters = max(m.get("cluster_pct", 0), m.get("insider_pct", 0), m.get("bundle_pct") or 0)
    out.append({"ok": top10 <= cfg["early_max_top10_pct"] and dev <= cfg["early_max_dev_pct"]
                and clusters <= cfg["early_max_cluster_pct"],
                "text": f"Clean wallets: top10 {top10:.0f}%, dev {dev:.1f}%, bundles/clusters {clusters:.0f}% "
                        f"(max {cfg['early_max_top10_pct']}/{cfg['early_max_dev_pct']}/{cfg['early_max_cluster_pct']}%)"})
    liq_pct = t["liq"] / max(t["mcap"], 1) * 100
    out.append({"ok": t["liq"] >= cfg["early_min_liquidity_usd"] and liq_pct >= cfg["early_min_liq_to_mcap_pct"],
                "text": f"Deep liquidity {fmt_usd(t['liq'])} = {liq_pct:.0f}% of market cap "
                        f"(needs {fmt_usd(cfg['early_min_liquidity_usd'])} and {cfg['early_min_liq_to_mcap_pct']}%)"})
    buyers = t.get("buyers_h1") or t["buys_h1"] // 2
    ratio = t["buys_h1"] / max(t["sells_h1"], 1)
    out.append({"ok": buyers >= cfg["early_min_buyers_1h"] and 1.0 <= ratio <= 3.0,
                "text": f"Organic demand: ~{buyers} buyers in 1h, {ratio:.1f}x more buys than sells "
                        f"(needs {cfg['early_min_buyers_1h']}+ buyers, 1-3x)"})
    peak = max((hist or {}).get("peak", 0), t["mcap"])
    dd = (1 - t["mcap"] / peak) * 100 if peak else 0
    watched = (now() - hist["first"]) / 60 if hist else 0
    pc1 = t["pc"].get("h1", 0)
    out.append({"ok": watched >= 30 and dd <= cfg["early_max_drawdown_pct"] and pc1 <= cfg["early_max_runup_1h_pct"]
                and t["pc"].get("m5", 0) > -15,
                "text": f"Holding its gains: watched {watched:.0f} min, {dd:.0f}% below peak, 1h {pc1:+.0f}% "
                        f"(needs 30+ min, max {cfg['early_max_drawdown_pct']}% below, max +{cfg['early_max_runup_1h_pct']}%)"})
    out.append({"ok": t["mcap"] <= cfg["early_max_mcap_usd"],
                "text": f"Market cap {fmt_usd(t['mcap'])} (max {fmt_usd(cfg['early_max_mcap_usd'])})"})
    for g in gates:
        if "faster than buys" in g["text"]:
            out.append(g)
    return out


def viral_prefilter(t, cfg):
    """📣 lane, step 1 (free): a young meme coin with its own X account, still small, still tradable."""
    if not cfg.get("viral_lane"):
        return "viral lane off"
    if (t["symbol"] or "").upper() in STABLE_OR_MAJOR:
        return "major/stable"
    age = t["age_h"]
    if age is None or not cfg["viral_min_age_hours"] <= age <= cfg["viral_max_age_days"] * 24:
        return "age out of viral range"
    if not cfg["viral_min_mcap_usd"] <= t["mcap"] <= cfg["viral_max_mcap_usd"]:
        return "market cap out of viral range"
    if t["liq"] < cfg["viral_min_liquidity_usd"] and not t.get("curve"):
        return "low liquidity"
    if not parse_x_handle(t["socials"].get("x")):
        return "no own X account"
    if t["pc"].get("h1", 0) < -35 or t["pc"].get("h6", 0) < -60:
        return "dumping"
    return None


def viral_signal(t, xp, handle, state, cfg):
    """Is the coin's X account blowing up? Followers per day since the account was made (works on first
    sight, for young accounts) or measured growth over the last 24h. Returns (ok, text, why)."""
    if not xp:
        return False, f"X @{handle} not found", []
    f, age_d = xp.get("followers") or 0, xp.get("age_days")
    per_day = f / max(age_d, 1) if age_d is not None else 0
    g = x_growth(state, handle, f)
    young = age_d is not None and age_d <= cfg["viral_max_account_age_days"]
    fast = young and per_day >= cfg["viral_min_followers_per_day"]
    growing = g is not None and g["pct"] >= cfg["viral_min_growth_24h_pct"] and g["added"] >= 200
    shrinking = g is not None and g["pct"] < -2
    ok = f >= cfg["viral_min_followers"] and (fast or growing) and not shrinking
    text = f"X @{handle}: {f:,} followers"
    if age_d is not None:
        text += f" in {age_d:.0f}d (~{per_day:,.0f}/day)"
    if g is not None:
        text += f", {g['pct']:+.0f}% in {g['hours']:.0f}h"
    text += (f" (needs {cfg['viral_min_followers']:,}+ and ~{cfg['viral_min_followers_per_day']}/day on an account "
             f"under {cfg['viral_max_account_age_days']}d, or +{cfg['viral_min_growth_24h_pct']}% in 24h)")
    why = [f"X @{handle} {f:,} followers" + (f", ~{per_day:,.0f}/day" if fast else "")
           + (f", {g['pct']:+.0f}% in 24h" if growing else "")]
    return ok, text, why


def viral_lane_gates(t, hist, safety_m, gates, x_ok, x_text, cfg):
    """📣 lane, step 3: viral X community + holders coming in + clean wallets + forming a base, before the spike."""
    m = safety_m or {}
    age = t["age_h"] or 0
    out = [{"ok": x_ok, "text": x_text},
           {"ok": cfg["viral_min_age_hours"] <= age <= cfg["viral_max_age_days"] * 24,
            "text": f"Age {fmt_age(age)} ({cfg['viral_min_age_hours']}h to {cfg['viral_max_age_days']}d)"},
           {"ok": cfg["viral_min_mcap_usd"] <= t["mcap"] <= cfg["viral_max_mcap_usd"],
            "text": f"Market cap {fmt_usd(t['mcap'])} ({fmt_usd(cfg['viral_min_mcap_usd'])} to "
                    f"{fmt_usd(cfg['viral_max_mcap_usd'])})"}]
    holders = m.get("holders") or 0
    out.append({"ok": holders >= cfg["viral_min_holders"],
                "text": f"{holders:,} holders (needs {cfg['viral_min_holders']}+)"})
    top10, single = m.get("top10_pct", 100), m.get("max_holder_pct", 100)
    out.append({"ok": top10 <= cfg["viral_max_top10_pct"] and single <= cfg["max_single_holder_pct"],
                "text": f"Spread out: top10 {top10:.0f}%, biggest wallet {single:.0f}% "
                        f"(max {cfg['viral_max_top10_pct']}% / {cfg['max_single_holder_pct']}%)"})
    pc1, pc6 = t["pc"].get("h1", 0), t["pc"].get("h6", 0)
    out.append({"ok": pc1 < 60 and pc6 < 100,
                "text": f"Before the spike: 1h {pc1:+.0f}%, 6h {pc6:+.0f}% (max +60% / +100%)"})
    watched = (now() - hist["first"]) / 3600 if hist else 0
    out.append({"ok": watched >= 1 and t["pc"].get("m5", 0) > -15,
                "text": f"Watched {watched:.1f}h (needs 1h+), not dropping now (5m {t['pc'].get('m5', 0):+.0f}%)"})
    for g in gates:  # not dumping / losing liquidity / losing holders over 3h, no bot holders
        if any(w in g["text"] for w in ("Market cap", "Liquidity", "Holders", "faster than buys")):
            out.append(g)
    return out


def fresh_prefilter(t, cfg):
    """🌱 lane, step 1 (free): a brand-new tiny coin that is alive. Returns reason or None."""
    if not cfg.get("fresh_lane"):
        return "fresh lane off"
    if (t["symbol"] or "").upper() in STABLE_OR_MAJOR:
        return "major/stable"
    age = t["age_h"]
    if age is None or not cfg["fresh_min_age_minutes"] / 60 <= age <= cfg["fresh_max_age_hours"]:
        return "not fresh"
    if not cfg["fresh_min_mcap_usd"] <= t["mcap"] <= cfg["fresh_max_mcap_usd"]:
        return "market cap out of fresh range"
    if not t.get("curve") and t["liq"] < min(3000, t["mcap"] * 0.08):
        return "no liquidity"
    if t["buys_h1"] < cfg["fresh_min_buys_1h"]:
        return "few buys"
    ratio = t["buys_h1"] / max(t["sells_h1"], 1)
    if not 0.8 <= ratio <= 5:
        return "one-sided trading"
    if t["pc"].get("h1", 0) < -35 or t["pc"].get("m5", 0) < -20:
        return "dumping"
    return None


def own_website(url):
    url = (url or "").lower()
    return bool(url) and not any(d in url for d in NOT_A_WEBSITE)


def fresh_project(t, gt, xp, handle, fs, cfg):
    """🌱 lane, step 2: does a real team/founder stand behind this launch?
    Returns (quality 0-12, reasons, x_ok, x_text). Without the coin's own X account it is never a 🌱."""
    gt = gt or {}
    q, why = 0.0, []
    sym = re.sub(r"[^a-z0-9]", "", (t.get("symbol") or "").lower())
    name_words = [w for w in re.findall(r"[a-z0-9]+", (t.get("name") or "").lower()) if len(w) >= 4]
    h = (handle or "").lower()
    related = bool(h) and ((len(sym) >= 3 and sym in h) or any(w in h for w in name_words)
                           or (len(h) >= 4 and h in re.sub(r"[^a-z0-9]", "", (t.get("name") or "").lower())))
    x_ok, x_text = False, "No own X account (a tweet or community link doesn't count)"
    if handle and not xp:
        x_text = f"X @{handle} not found"
    elif xp:
        f, made = xp.get("followers") or 0, xp.get("age_days")
        older = (made or 0) - (t["age_h"] or 0) / 24
        if f >= 50_000 and not related:
            x_text = f"X @{handle} ({f:,} followers) looks borrowed: name doesn't match the coin"
        else:
            x_ok = True
            q += 1
            if related:
                q += 0.5
            if older >= cfg["fresh_min_x_account_age_days"]:
                q += 2; why.append(f"X made {older:.0f}d before the coin")
                if older >= 180:
                    q += 1
            q += 2 if f >= 5000 else 1 if f >= 500 else 0
            if (xp.get("tweets") or 0) >= 30:
                q += 0.5
            why.insert(0, f"X @{handle} {f:,} followers")
            x_text = (f"Own X @{handle}: {f:,} followers, made "
                      f"{'?' if made is None else f'{older:.0f}d'} before the coin")
    site = next((w for w in (gt.get("websites") or []) + [t["socials"].get("website")] if own_website(w)), None)
    if site:
        q += 1.5; why.append("website")
    if gt.get("telegram") or t["socials"].get("telegram"):
        q += 0.5; why.append("Telegram")
    desc = gt.get("description") or ""
    if len(desc) >= 60:
        q += 0.5
    text = " ".join([t.get("name") or "", t.get("symbol") or "", desc, " ".join(gt.get("categories") or [])]).lower()
    words = set(re.findall(r"[a-z0-9]+", text))
    hits = [k for k in cfg["tech_keywords"] if (k in words if len(k) <= 3 else k in text)]
    if hits:
        q += 1; why.append(f"tech theme ({', '.join(hits[:2])})")
    if t.get("profile_paid") or t.get("boosts"):
        q += 1; why.append("dev paid for DexScreener profile/boost")
    if fs and (fs.get("named_holders") or fs.get("buyers_6h")):
        q += 1.5; why.append("FOMO traders bought")
    if t["chain"] in cfg["new_chains"]:
        q += 1; why.append(f"new chain ({t['chain']})")
    return round(q, 1), why, x_ok, x_text


def fresh_lane_gates(t, hist, safety_m, gates, quality, x_ok, x_text, cfg):
    """🌱 lane, step 3: brand new + real founder + clean wallets + organic buying + holding up."""
    m = safety_m or {}
    age = t["age_h"] or 0
    out = [{"ok": cfg["fresh_min_age_minutes"] / 60 <= age <= cfg["fresh_max_age_hours"],
            "text": f"Age {fmt_age(age)} ({cfg['fresh_min_age_minutes']}m to {cfg['fresh_max_age_hours']}h)"},
           {"ok": cfg["fresh_min_mcap_usd"] <= t["mcap"] <= cfg["fresh_max_mcap_usd"],
            "text": f"Tiny cap {fmt_usd(t['mcap'])} ({fmt_usd(cfg['fresh_min_mcap_usd'])} to "
                    f"{fmt_usd(cfg['fresh_max_mcap_usd'])})"},
           {"ok": x_ok, "text": x_text},
           {"ok": quality >= cfg["fresh_min_quality"],
            "text": f"Founder/project signals {quality:.0f}/12 (needs {cfg['fresh_min_quality']}+)"}]
    holders = m.get("holders") or 0
    out.append({"ok": holders >= cfg["fresh_min_holders"],
                "text": f"{holders} holders (needs {cfg['fresh_min_holders']}+)"})
    top10, single = m.get("top10_pct", 100), m.get("max_holder_pct", 100)
    dev = max(m.get("creator_pct", 0), m.get("owner_pct", 0))
    clusters = max(m.get("cluster_pct", 0), m.get("insider_pct", 0), m.get("bundle_pct") or 0)
    out.append({"ok": top10 <= cfg["fresh_max_top10_pct"] and single <= cfg["fresh_max_single_holder_pct"]
                and dev <= cfg["fresh_max_dev_pct"] and clusters <= cfg["fresh_max_cluster_pct"],
                "text": f"Clean wallets: top10 {top10:.0f}%, biggest {single:.0f}%, dev {dev:.1f}%, "
                        f"bundles/clusters {clusters:.0f}% (max {cfg['fresh_max_top10_pct']}/"
                        f"{cfg['fresh_max_single_holder_pct']}/{cfg['fresh_max_dev_pct']}/{cfg['fresh_max_cluster_pct']}%)"})
    ratio = t["buys_h1"] / max(t["sells_h1"], 1)
    out.append({"ok": t["buys_h1"] >= cfg["fresh_min_buys_1h"] and 0.8 <= ratio <= 5,
                "text": f"Real buying: {t['buys_h1']} buys / {t['sells_h1']} sells in 1h "
                        f"(needs {cfg['fresh_min_buys_1h']}+ buys, 0.8-5x)"})
    peak = max((hist or {}).get("peak", 0), t["mcap"])
    dd = (1 - t["mcap"] / peak) * 100 if peak else 0
    watched = (now() - hist["first"]) / 60 if hist else 0
    out.append({"ok": watched >= 10 and dd <= cfg["fresh_max_drawdown_pct"] and t["pc"].get("m5", 0) > -20,
                "text": f"Holding up: watched {watched:.0f} min, {dd:.0f}% below its peak, 5m "
                        f"{t['pc'].get('m5', 0):+.0f}% (needs 10+ min, max {cfg['fresh_max_drawdown_pct']}% below)"})
    for g in gates:
        if "faster than buys" in g["text"]:
            out.append(g)
    return out


def score_token(t, safety_m, verdict, social, state, cfg):
    """Score 0-100: staying 25, traction 20, FOMO app 15, holders 13, hype 12, momentum 10, upside 5."""
    parts, why = {}, []
    hist = state["history"].get(t["key"])
    liq, mcap = t["liq"], max(t["mcap"], 1)
    vol_h1 = t["vol"].get("h1", 0)
    buys, sells = t["buys_h1"], t["sells_h1"]
    vol_hour = typical_hourly_volume(t)                            # last hour, or 6h/24h average if higher
    vol_day = max(t["vol"].get("h24", 0), vol_hour * 24 if (t["age_h"] or 0) >= 24 else vol_hour)
    trades_hour = max(buys + sells, (t.get("txns_h24") or 0) / 24)

    # Traction (20)
    tr = 8 * logscale(liq, 10_000, 250_000)
    tr += 8 * clamp((vol_day / mcap) / 1.0)                         # 100% of market cap traded per day = full
    tr += 5 * logscale(vol_hour, 5_000, 200_000)
    tr += 6 * logscale(trades_hour, 50, 2_000)
    ratio = buys / max(sells, 1)
    if 1.1 <= ratio <= 3:
        tr += 5; why.append(f"buyers dominate ({ratio:.1f}x more buys)")
    elif 0.9 <= ratio < 1.1 or 3 < ratio <= 5:
        tr += 3
    if t.get("buyers_h1"):
        tr += 3 * logscale(t["buyers_h1"], 30, 900)
    parts["traction"] = round(tr * 20 / 35, 1)

    # Momentum (8)
    pc = t["pc"]
    mo = 4 * clamp(pc.get("h1", 0) / 30) + 4 * clamp(pc.get("h6", 0) / 80) + 3 * clamp(pc.get("h24", 0) / 150)
    if pc.get("m5", 0) > -10:
        mo += 4
    elif pc.get("m5", 0) < -25:
        mo -= 5
    if pc.get("h1", 0) > 1000 or pc.get("h6", 0) > 3000:
        mo -= 6; why.append("already pumped hard")
    momentum_raw = clamp(mo, -10, 15)

    # Holders (15)
    holders = (safety_m or {}).get("holders", 0)
    ho = 8 * logscale(holders, 100, 3_000)
    growth = holder_growth_per_hour(hist, holders)
    if growth is not None:
        ho += 4 * logscale(max(growth, 1), 5, 300)
    top10 = (safety_m or {}).get("top10_pct", 100)
    ho += 3 if top10 < 15 else 1.5 if top10 < 25 else 0
    parts["holders"] = round(ho * 13 / 15, 1)

    # Social / hype (25)
    so = 0.0
    if t["socials"].get("x"):
        so += 3
    if t["socials"].get("website"):
        so += 2
    if t["socials"].get("telegram"):
        so += 2
    xp = social.get("x")
    if xp:
        so += 6 * logscale(xp["followers"], 200, 20_000)
        if xp["followers"] >= 2000:
            why.append(f"X {xp['followers']:,} followers")
    if t["profile"]:
        so += 1
    if t["boosts"]:
        so += 2
    if t["cto"]:
        so += 3; why.append("community takeover")
    if t["trending"]:
        so += 3; why.append("trending on GeckoTerminal")
    if social.get("cg_trending"):
        so += 4; why.append("trending on CoinGecko")
    if social.get("biz"):
        so += min(3, social["biz"]); why.append(f"{social['biz']} mentions on 4chan /biz/")
    parts["social"] = round(min(so, 25) * 12 / 25, 1)

    buzz = buzz_meter(t, hist, social, holders)
    parts["momentum"] = round(momentum_raw * 6 / 15 + buzz / 25, 1)  # price trend 6 + buzz meter 4

    fs = social.get("fomo")
    fp, fwhy = fomo.points(fs)
    parts["fomo"] = round(fp, 1)
    why = fwhy + why

    stay, gates, stay_why = staying_power(t, hist, holders, cfg)
    parts["staying"] = stay
    why = stay_why + why

    # Upside (5): room to grow
    parts["upside"] = 5 if mcap <= 1_000_000 else 3.5 if mcap <= 5_000_000 else 2 if mcap <= 20_000_000 else 0.5

    total = sum(parts.values()) - verdict["penalty"]
    if not verdict["verified"]:
        total = min(total, 60)
    if verdict["rejects"]:
        total = min(total, 40)
    if liq >= 50_000:
        why.insert(0, f"${liq/1000:.0f}k liquidity")
    if holders >= 500:
        why.append(f"{holders:,} holders")
    fast = fast_lane_gates(t, hist, holders, fs, gates, cfg)
    smart = smart_lane_gates(t, hist, holders, fs, gates, cfg)
    project, quality, qwhy = project_lane_gates(t, hist, holders, fs, gates, social.get("gt"), social.get("x"), cfg)
    if social.get("gt") is not None and not quality:
        quality, qwhy = project_quality(t, social.get("gt"), social.get("x"), cfg)
    early = early_lane_gates(t, hist, holders, safety_m, gates, quality if social.get("gt") is not None else None, cfg)
    tracked, tracked_call = tracked_lane_gates(t, safety_m, gates, state, cfg)
    score_token.last = {"gates": gates, "buzz": buzz, "fast_gates": fast, "smart_gates": smart,
                        "tracked_gates": tracked, "tracked_call": tracked_call,
                        "project_gates": project, "early_gates": early, "quality": quality, "quality_why": qwhy}
    return round(clamp(total, 0, 100), 1), parts, why[:6]


# --------------------------------------------------------------------------- alerts

def fmt_usd(v):
    if v is None:
        return "?"
    if v >= 1e9:
        return f"${v/1e9:.2f}B"
    if v >= 1e6:
        return f"${v/1e6:.2f}M"
    if v >= 1e3:
        return f"${v/1e3:.0f}k"
    return f"${v:.0f}"


def fmt_age(h):
    if h is None:
        return "?"
    if h < 1:
        return f"{h*60:.0f}m"
    if h < 48:
        return f"{h:.1f}h"
    return f"{h/24:.0f}d"


def links_for(t):
    chain, addr = t["chain"], t["address"]
    links = {"chart": t.get("url") or f"https://dexscreener.com/{chain}/{addr}",
             "x_search": f"https://x.com/search?q={urllib.parse.quote('$' + (t['symbol'] or '') + ' OR ' + addr)}&f=live"}
    bm = BUBBLEMAPS_CHAIN.get(chain)
    if bm:
        links["bubblemap"] = f"https://v2.bubblemaps.io/map?address={addr}&chain={bm}"
    if chain == "solana":
        links["rugcheck"] = f"https://rugcheck.xyz/tokens/{addr}"
    elif chain in GOPLUS_CHAIN:
        links["goplus"] = f"https://gopluslabs.io/token-security/{GOPLUS_CHAIN[chain]}/{addr}"
    for k in ("x", "telegram", "website"):
        if t["socials"].get(k):
            links[k] = t["socials"][k]
    return links


def push(title, message, click=None, actions=None, tags=None, priority=4):
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic or os.environ.get("DRY_RUN") == "1":
        log(f"  [push skipped] {title}")
        return False
    payload = {"topic": topic, "title": title, "message": message, "tags": tags or [], "priority": priority}
    if click:
        payload["click"] = click
    if actions:
        payload["actions"] = actions[:3]
    req = urllib.request.Request("https://ntfy.sh/", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=20, context=SSL_CTX).read()
        return True
    except Exception as e:
        log(f"  push failed: {e}")
        return False


def alerts_today(state):
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return sum(1 for a in state["alerts"] if a.get("day") == day)


def notify_fomo_buys(state):
    """Notify the first observed ResellCalendar buy per chain/contract; retry failures.

    These are activity notifications, independent of scoring, quiet hours and coin alert caps.
    They do not mark the coin as alerted, so a later qualifying coin alert still works.
    """
    pending = state.setdefault("fomo_buy_pending", {})
    notified = state.setdefault("fomo_buy_notified", {})
    # Keep this ledger permanently, including after a coin disappears from the overview.
    coins_notified = state.setdefault("fomo_buy_coins_notified", {})
    sent = 0
    for eid, trade in list(pending.items()):
        coin_key = fomo.token_key(trade["chain"], trade["address"])
        if eid in notified or coin_key in coins_notified:
            if eid in notified:
                coins_notified.setdefault(coin_key, notified[eid])
            del pending[eid]
            continue
        chart = ("https://dexscreener.com/" + urllib.parse.quote(trade["chain"], safe="")
                 + "/" + urllib.parse.quote(trade["address"], safe=""))
        stamp = datetime.fromtimestamp(trade["ts"], timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        amount = f"${trade['usd']:,.2f}" if trade["usd"] else "unknown amount"
        title = f"ResellCalendar bought ${trade['symbol']} ({trade['chain']})"
        message = (f"FOMO buy: {amount}\nTime: {stamp}\nContract: {trade['address']}\n"
                   "Trader activity alert; score and scam checks are not required for this notification.")
        if push(title, message, click=chart, tags=["eyes"], priority=4):
            notified[eid] = now()
            coins_notified[coin_key] = notified[eid]
            del pending[eid]
            sent += 1
            save_state(state)
    return sent


def in_quiet_hours(cfg):
    q = cfg.get("quiet_hours_utc") or []
    return datetime.now(timezone.utc).hour in q


def maybe_alert(entry, state, cfg, cycle_alerts):
    t = entry
    if entry["key"] in state["alerted"]:
        return False
    if entry["rejects"] or not entry["verified"]:
        return False
    normal = entry["score"] >= cfg["alert_min_score"] and all(g["ok"] for g in entry.get("gates") or [{"ok": False}])
    fast = (not normal and entry.get("fast_gates") and entry["score"] >= cfg["fomo_fast_min_score"]
            and all(g["ok"] for g in entry["fast_gates"]))
    smart = (not normal and not fast and entry.get("smart_gates") and entry["score"] >= cfg["smart_min_score"]
             and all(g["ok"] for g in entry["smart_gates"]))
    project = (not normal and not fast and not smart and entry.get("project_gates")
               and entry["score"] >= cfg["project_min_score"] and all(g["ok"] for g in entry["project_gates"]))
    early = (not normal and not fast and not smart and not project and entry.get("early_gates")
             and entry["score"] >= cfg["early_min_score"] and all(g["ok"] for g in entry["early_gates"]))
    fresh = (not normal and not fast and not smart and not project and not early and cfg.get("fresh_lane")
             and entry.get("fresh_gates") and all(g["ok"] for g in entry["fresh_gates"]))
    viral = (not normal and not fast and not smart and not project and not early and not fresh
             and cfg.get("viral_lane") and entry.get("viral_gates") and all(g["ok"] for g in entry["viral_gates"]))
    if t["mcap"] < cfg["min_mcap_usd"] or t["liq"] < cfg["min_liquidity_usd"]:
        # Only scanned because a watched trader bought it: below the other lanes' size minimums.
        normal = fast = smart = project = early = False  # fresh/viral have their own small-cap ranges
    tracked = (not any((normal, fast, smart, project, early, fresh, viral)) and cfg.get("tracked_lane")
               and entry.get("tracked_gates") and entry["score"] >= cfg["tracked_min_score"]
               and all(g["ok"] for g in entry["tracked_gates"]))
    if not (normal or fast or smart or project or early or fresh or viral or tracked):
        return False
    for lane, on, cap in (("project", project, cfg["project_max_per_day"]), ("early", early, cfg["early_max_per_day"]),
                          ("fresh", fresh, cfg.get("fresh_max_per_day", 4)),
                          ("viral", viral, cfg.get("viral_max_per_day", 3)),
                          ("tracked", tracked, cfg["tracked_max_per_day"])):
        if not on:
            continue
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        same = lambda a: a.get("kind") == lane and (lane != "tracked" or str(
            (a.get("tracked_call") or {}).get("trader", "")).casefold() == entry["tracked_call"]["trader"].casefold())
        if sum(1 for a in state["alerts"] if a.get("day") == day and same(a)) >= cap:
            return False  # tracked: cap per watched trader
        scan = state["stats"].get("cycles", 0)
        if state.get(f"_{lane}_scan", object()) == scan:
            return False  # max 1 per scan
        state[f"_{lane}_scan"] = scan
    if smart:
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if sum(1 for a in state["alerts"] if a.get("day") == day and a.get("kind") == "smart") >= cfg["smart_max_per_day"]:
            return False
        scan = state["stats"].get("cycles", 0)
        if "_smart_scan" in state and state["_smart_scan"] == scan:
            return False  # max 1 smart-money alert per scan
        state["_smart_scan"] = scan
    if cycle_alerts >= cfg["max_alerts_per_cycle"]:
        return False
    if alerts_today(state) >= NTFY_DAILY_CEILING:
        return False  # hard free-tier ceiling, even for exceptional scores
    if (alerts_today(state) >= cfg["max_alerts_per_day"] or in_quiet_hours(cfg)) and entry["score"] < cfg["exceptional_score"]:
        return False
    kind = ("fomo" if fast else "smart" if smart else "project" if project else "early" if early
            else "fresh" if fresh else "viral" if viral else "tracked" if tracked else "gem" if (t["age_h"] or 0) <= cfg["gem_max_age_hours"] else "survivor")
    icon, label = {"tracked": ("👀", "Filtered trader call"), "fomo": ("🔥", "FOMO hype"), "smart": ("🐋", "Smart money"), "project": ("🧩", "Early project"),
                   "early": ("🚀", "Early launch"), "fresh": ("🌱", "Fresh launch"), "viral": ("📣", "Viral meme"), "gem": ("💎", "Gem"), "survivor": ("🏆", "Survivor")}[kind]
    call = entry.get("tracked_call")
    if call:
        label = f"{call['trader']} alert" if tracked else f"{call['trader']} alert · {label}"
    title = f"{icon} {label}: ${t['symbol']} ({t['chain']}) score {entry['score']:.0f}"
    lines = [
        f"MC {fmt_usd(t['mcap'])} · Liq {'bonding curve' if entry.get('curve') and not t['liq'] else fmt_usd(t['liq'])}"
        f" · Age {fmt_age(t['age_h'])}",
        f"1h: {t['pc'].get('h1', 0):+.0f}% · vol {fmt_usd(t['vol'].get('h1'))} · {t['buys_h1']} buys / {t['sells_h1']} sells",
        f"Buzz {entry.get('buzz', 0)}/100 · staying power {entry['parts'].get('staying', 0):.0f}/25",
    ]
    fs = entry.get("fomo")
    call = entry.get("tracked_call")
    if call:
        lines.append(f"{call['trader']} buy observed; first checked at MC {fmt_usd(call['observed_mcap'])}, "
                     f"now {fmt_usd(t['mcap'])}. No later sell observed in the partial feed.")
    if fs:
        line = f"FOMO app: {fs['holders_n']} traders hold, {fs['buyers_6h']} bought (6h)"
        names = fs["good_holders"] or fs["holders"] or fs["top_buyers"]
        if names:
            line += ": " + ", ".join(names[:3])
        if fs["rank"]:
            line += f" · #{fs['rank']} trending"
        lines.append(line)
    if fast:
        lines.append("Young coin - early FOMO alert, higher risk")
    if early:
        lines.append("Project: " + ", ".join((entry.get("quality_why") or [])[:4]))
        lines.append("Young coin (under 6h) - real project with organic demand, still higher risk")
    if fresh:
        lines.append("Founder: " + ", ".join((entry.get("fresh_why") or [])[:4]))
        lines.append("Brand new and tiny - real team, clean wallets, but most launches still die. Size small.")
    if viral:
        lines.append("Community: " + ", ".join((entry.get("viral_why") or [])[:2]))
        lines.append("Early: its X community is growing fast before the coin ran - memes can also just fade")
    if project:
        lines.append("Project: " + ", ".join((entry.get("quality_why") or [])[:4]))
        lines.append("Early: real project forming a base before a run - it may also never run")
    if smart:
        if fs and fs.get("spotted_mcap"):
            lines.append(f"FOMO traders spotted it at {fmt_usd(fs['spotted_mcap'])}, now {fmt_usd(t['mcap'])}")
        lines.append("Early: top FOMO traders are in before the move - it may also never run")
    m = entry.get("safety") or {}
    safety_line = f"Safe ✓ top10 {m.get('top10_pct', 0):.0f}% · dev {max(m.get('creator_pct', 0), m.get('owner_pct', 0)):.1f}%"
    if m.get("holders"):
        safety_line += f" · {m['holders']:,} holders"
    lines.append(safety_line)
    if entry["why"]:
        lines.append("Why: " + ", ".join(entry["why"][:4]))
    if entry["warnings"]:
        lines.append("⚠ " + "; ".join(entry["warnings"][:2]))
    lines.append("Not financial advice - memecoins can go to zero.")
    links = entry["links"]
    actions = [{"action": "view", "label": "Chart", "url": links["chart"]}]
    if links.get("bubblemap"):
        actions.append({"action": "view", "label": "Bubblemap", "url": links["bubblemap"]})
    actions.append({"action": "view", "label": "X posts", "url": links["x_search"]})
    sent = push(title, "\n".join(lines), click=links["chart"], actions=actions,
                tags=[{"tracked": "eyes", "fomo": "fire", "smart": "whale", "project": "jigsaw", "early": "rocket", "fresh": "seedling", "viral": "loudspeaker", "gem": "gem", "survivor": "trophy"}[kind]], priority=5 if entry["score"] >= cfg["exceptional_score"] else 4)
    rec = {"key": t["key"], "ts": now(), "day": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
           "kind": kind, "symbol": t["symbol"], "name": t["name"], "chain": t["chain"], "address": t["address"],
           "score": entry["score"], "mcap": t["mcap"], "price": t.get("price"), "liq": t["liq"],
           "age_h": t["age_h"], "why": entry["why"], "warnings": entry["warnings"], "links": links,
           "image": t.get("image"), "sent": sent,
           "vol": t.get("vol"), "pc": t.get("pc"), "buys_h1": t.get("buys_h1"), "sells_h1": t.get("sells_h1"),
           "safety": entry.get("safety"), "parts": entry.get("parts"), "x": entry.get("x"),
           "socials": t.get("socials"), "dex": t.get("dex"), "url": t.get("url"), "biz": entry.get("biz"),
           "trending": t.get("trending"), "cto": t.get("cto"), "boosts": t.get("boosts"),
           "cg_trending": entry.get("cg_trending"), "fast_gates": entry.get("fast_gates"), "fomo": entry.get("fomo"), "buzz": entry.get("buzz"),
           "tracked_gates": entry.get("tracked_gates"), "tracked_call": call,
           "gates": (entry.get("tracked_gates") if tracked else entry.get("fast_gates") if fast else entry.get("smart_gates") if smart
                     else entry.get("project_gates") if project else entry.get("early_gates") if early
                     else entry.get("fresh_gates") if fresh else entry.get("viral_gates") if viral
                     else entry.get("gates")),
           "viral_gates": entry.get("viral_gates"), "viral_why": entry.get("viral_why"),
           "fresh_gates": entry.get("fresh_gates"), "fresh_quality": entry.get("fresh_quality"),
           "fresh_why": entry.get("fresh_why"), "curve": entry.get("curve"),
           "quality": entry.get("quality"), "quality_why": entry.get("quality_why")}
    state["alerted"][t["key"]] = {"ts": rec["ts"], "score": entry["score"], "mcap": t["mcap"]}
    state["alerts"].insert(0, rec)
    log(f"  ALERT {title}")
    return True


# --------------------------------------------------------------------------- cycle

def scan_cycle(http, state, cfg, ctx):
    t0 = now()
    if ctx.get("rpc"):
        ctx["rpc"].calls = 0
        wallet_events = wallet_watch.poll(state, ctx["rpc"], cfg, log)
        if wallet_events:
            fomo.absorb(state, wallet_events)
            log(f"Direct wallet watch: {len(wallet_events)} new buys/sells")
        evm_events = evm_watch.poll(state, cfg, log)
        if evm_events:
            fomo.absorb(state, evm_events)
            log(f"Direct EVM wallet watch: {len(evm_events)} new buys/sells")
    ctx["gt_trending"], ctx["cto"], ctx["profile"], ctx["boost"] = set(), set(), set(), {}
    seeds = discover(http, cfg, ctx, state)
    pairs = ds_market(http, seeds)
    gt_fallback(http, seeds, pairs, state, cfg)
    tokens, skipped, built, quiet = [], {}, {}, []
    for k, seed in seeds.items():
        t = build_token(seed, pairs.get(k), ctx)
        if not t:
            skipped["no market data"] = skipped.get("no market data", 0) + 1
            continue
        built[k] = t
        fsk = fomo.stats(state, k)
        reason = prefilter(t, cfg, quiet_ok=fomo.has_signal(fsk) or bool(fsk and fsk.get("named_holders", 0) >= 1),
                           tracked=bool(tracked_candidate(state, k, cfg)))
        if reason:
            skipped[reason] = skipped.get(reason, 0) + 1
            if reason in ("few trades", "low volume") and t["chain"] == "solana":
                quiet.append(t)  # maybe FOMO traders are buying it quietly: checked on-chain below
            continue
        tokens.append(t)

    # Rank by a quick pre-score so deep checks go to the most promising tokens first.
    def quick(t):
        dummy = {"verified": True, "rejects": [], "warnings": [], "penalty": 0}
        return score_token(t, {}, dummy, {}, state, cfg)[0]
    tokens.sort(key=lambda t: (bool(tracked_candidate(state, t["key"], cfg)),
                               bool(fomo.stats(state, t["key"])), quick(t)), reverse=True)

    fresh = [t for t in built.values() if fresh_prefilter(t, cfg) is None]
    viral = [t for t in built.values() if viral_prefilter(t, cfg) is None]
    update_watch(state, seeds, pairs, {k: t for k, t in built.items() if k in {x["key"] for x in tokens}}, cfg,
                 {t["key"] for t in fresh + viral})
    for t in tokens:
        cached = state["safety_cache"].get(t["key"])
        record_history(state, t, ((cached or {}).get("data") or {}).get("holders"))
    corpus = biz_corpus(http, ctx)
    cg = coingecko_trending(http, ctx)
    budget = {"deep": min(int(cfg["deep_checks_per_cycle"]), MAX_DEEP_CHECKS), "alerts": 4, "gt_info": 3,
              "fresh": min(int(cfg.get("fresh_deep_checks_per_cycle", 4)), 5),
              "fresh_gt": min(int(cfg.get("fresh_info_lookups_per_cycle", 4)), 6),
              "viral": min(int(cfg.get("viral_deep_checks_per_cycle", 3)), 5),
              "viral_x": min(int(cfg.get("viral_x_lookups_per_cycle", 6)), 10)}
    results = []
    for t in tokens:
        entry = evaluate(http, state, cfg, t, corpus, cg, budget, "deep")
        if entry:
            results.append(entry)
    fresh_scan(http, state, cfg, fresh, results, corpus, cg, budget)
    viral_scan(http, state, cfg, viral, results, corpus, cg, budget)
    rescore_alerts(http, state, cfg, built, results, corpus, cg, budget)
    lookup_fomo_holders(state, results)
    if ctx.get("rpc"):
        safe = [e for e in results if e["chain"] == "solana" and not e["rejects"] and e["key"] not in state["alerted"]]
        safe.sort(key=lambda e: e["score"], reverse=True)
        quiet.sort(key=lambda t: t["liq"], reverse=True)
        fomo_chain.run_cycle(state, ctx["rpc"], [(e["key"], e["address"]) for e in safe[:4]]
                             + [(t["key"], t["address"]) for t in quiet], log, reset_budget=False)

    results.sort(key=lambda e: e["score"], reverse=True)
    sent = 0
    for e in results:
        if maybe_alert(e, state, cfg, sent):
            sent += 1
    if sent:
        publish_alerts(state)
    merge_board(state, results)
    return finish_cycle(state, t0, seeds, tokens, results, skipped, sent, len(fresh))


def evaluate(http, state, cfg, t, corpus, cg, budget, pool):
    """Safety + social + score for one token. None if its safety check has to wait for a later cycle."""
    cached = state["safety_cache"].get(t["key"])
    ttl = 1200 if (t["age_h"] or 0) < 24 or tracked_candidate(state, t["key"], cfg) else 3600
    if cached and now() - cached["ts"] < ttl:
        m = cached["data"]
    elif budget[pool] > 0:
        budget[pool] -= 1
        if t["chain"] == "solana":
            m = safety_solana(http, t, cfg)
        elif t["chain"] == elysium_safety.CHAIN:
            # No GoPlus data: own on-chain check, only for coins a watched trader just bought.
            m = (elysium_safety.check(t, cfg, same_size_cluster_pct=same_size_cluster_pct)
                 if tracked_candidate(state, t["key"], cfg) else None)
        else:
            m = safety_goplus(http, t, cfg)
        state["safety_cache"][t["key"]] = {"ts": now(), "data": m}
    elif cached:
        m = cached["data"]  # a slightly older check is fine for the dashboard
    else:
        return None
    verdict = judge_safety(m, t, cfg)
    social = {"cg_trending": (t["symbol"] or "").upper() in cg, "biz": biz_mentions(corpus, t),
              "fomo": fomo.stats(state, t["key"])}
    fs = social["fomo"]
    if fs and (fs["named_holders"] or fs["fresh_buyers"]):
        spotted = state.setdefault("fomo_spotted", {}).setdefault(t["key"], {"ts": now(), "mcap": t["mcap"]})
        fs["spotted_mcap"], fs["spotted_h"] = spotted["mcap"], round((now() - spotted["ts"]) / 3600, 1)
    young = (cfg.get("early_lane") and cfg["early_min_age_hours"] <= (t["age_h"] or 0) <= cfg["early_max_age_hours"]
             and t["liq"] >= cfg["early_min_liquidity_usd"] and t["mcap"] <= cfg["early_max_mcap_usd"])
    holders_ok = (cfg.get("project_lane") and fs and fs["named_holders"] >= cfg["project_min_fomo_holders"]
                  and t["mcap"] <= cfg["project_max_mcap_usd"])
    if not verdict["rejects"] and (young or holders_ok):
        social["gt"] = gt_info(http, state, t, budget)
    if not verdict["rejects"]:
        social["x"] = x_profile(http, state, parse_x_handle(t["socials"].get("x")))
    record_history(state, t, (m or {}).get("holders"))
    score, parts, why = score_token(t, m, verdict, social, state, cfg)
    extra = score_token.last
    if extra["tracked_gates"]:
        safety_ts = (state["safety_cache"].get(t["key"]) or {}).get("ts", 0)
        extra["tracked_gates"].append({"ok": now() - safety_ts <= 1200,
                                       "text": "Safety checked within 20 minutes"})
        # Keep actual observations, not reconstructed candles, for future signal evaluation.
        state.setdefault("tracked_audit", []).append({"ts": now(), "key": t["key"], "score": score,
            "mcap": t["mcap"], "liq": t["liq"], "call": extra["tracked_call"],
            "gates": extra["tracked_gates"], "verified": verdict["verified"], "rejects": verdict["rejects"]})
        del state["tracked_audit"][:-5000]
    return {**{k: t[k] for k in ("key", "chain", "address", "symbol", "name", "url", "price", "liq", "mcap",
                                 "vol", "pc", "buys_h1", "sells_h1", "age_h", "socials", "trending", "cto",
                                 "boosts", "image", "dex", "sources")},
            "score": score, "parts": parts, "why": why, "safety": m, "verified": verdict["verified"],
            "rejects": verdict["rejects"], "warnings": verdict["warnings"], "links": links_for(t),
            "x": social.get("x"), "biz": social.get("biz"), "cg_trending": social.get("cg_trending"),
            "gates": extra["gates"], "fast_gates": extra["fast_gates"], "smart_gates": extra["smart_gates"],
            "tracked_gates": extra["tracked_gates"], "tracked_call": extra["tracked_call"],
            "project_gates": extra["project_gates"], "early_gates": extra["early_gates"],
            "quality": extra["quality"], "quality_why": extra["quality_why"],
            "buzz": extra["buzz"],
            "fomo": social.get("fomo"), "checked": now()}


def gt_x_handle(gt):
    h = ((gt or {}).get("twitter") or "").strip().lstrip("@")
    if "/" in h:
        return parse_x_handle(h if h.startswith("http") else "https://" + h)
    return h if re.fullmatch(r"[A-Za-z0-9_]{1,15}", h) else None


def fresh_scan(http, state, cfg, cands, results, corpus, cg, budget):
    """🌱 Fresh launches (often under $10k): free filters first, then project info (GeckoTerminal, a few
    lookups per cycle), the X account, and only for coins with a real founder behind them a scam check."""
    by_key = {e["key"]: e for e in results}
    info = state.setdefault("gt_info", {})
    cands = [t for t in cands if t["key"] not in state["alerted"]]
    cands.sort(key=lambda t: (t["key"] in info, bool(t["socials"]), bool(fomo.stats(state, t["key"])),
                              t["buys_h1"]), reverse=True)
    for t in cands:
        k = t["key"]
        cached = state["safety_cache"].get(k)
        record_history(state, t, ((cached or {}).get("data") or {}).get("holders"))
        gt = gt_info(http, state, t, budget, "fresh_gt")
        if k not in info and not t["socials"]:
            continue  # project info not looked up yet: a later cycle
        handle = parse_x_handle(t["socials"].get("x")) or gt_x_handle(gt)
        if not handle:
            continue  # no own X account: memes without a team are not 🌱
        xp = x_profile(http, state, handle)
        fs = fomo.stats(state, k)
        quality, why, x_ok, x_text = fresh_project(t, gt, xp, handle, fs, cfg)
        if not x_ok or quality < cfg["fresh_min_quality"]:
            continue
        e = by_key.get(k) or evaluate(http, state, cfg, t, corpus, cg, budget, "fresh")
        if not e:
            continue  # scam check budget used up: next cycle
        e["x"] = e.get("x") or xp
        e["fresh_gates"] = fresh_lane_gates(t, state["history"].get(k), e["safety"], e["gates"], quality,
                                            x_ok, x_text, cfg)
        e["fresh_quality"], e["fresh_why"], e["curve"] = quality, why, t.get("curve")
        if k not in by_key and not e["rejects"]:
            results.append(e)
            by_key[k] = e


def viral_scan(http, state, cfg, cands, results, corpus, cg, budget):
    """📣 Viral memes: the coin's X account gains followers fast (a community forming), often while the
    coin is still quiet and small. Quiet coins skip the normal volume filter here."""
    by_key = {e["key"]: e for e in results}
    xc = state["x_cache"]
    cands = [t for t in cands if t["key"] not in state["alerted"]]
    cands.sort(key=lambda t: ((parse_x_handle(t["socials"].get("x")) or "").lower() in xc, t["mcap"] <= 500_000,
                              t["buys_h1"]), reverse=True)
    for t in cands:
        k = t["key"]
        cached = state["safety_cache"].get(k)
        record_history(state, t, ((cached or {}).get("data") or {}).get("holders"))
        handle = parse_x_handle(t["socials"].get("x"))
        xp = x_profile(http, state, handle, budget, "viral_x")
        if handle.lower() not in xc:
            continue  # looked up in a later cycle
        ok, text, why = viral_signal(t, xp, handle, state, cfg)
        if not ok:
            continue
        e = by_key.get(k) or evaluate(http, state, cfg, t, corpus, cg, budget, "viral")
        if not e:
            continue  # scam check budget used up: next cycle
        e["x"] = e.get("x") or xp
        e["viral_gates"] = viral_lane_gates(t, state["history"].get(k), e["safety"], e["gates"], ok, text, cfg)
        e["viral_why"], e["curve"] = why, t.get("curve")
        if k not in by_key and not e["rejects"]:
            results.append(e)
            by_key[k] = e


def lookup_fomo_holders(state, results):
    """Ask FOMO which traders hold the most promising safe coin (1 per cycle, 15 a day, needs the key)."""
    picks = [e for e in results if not e["rejects"] and e["verified"] and e["key"] not in state["alerted"]
             and fomo.wants_lookup(state, e["key"])
             and (fomo.has_signal(e.get("fomo")) or e["score"] >= 45)]
    if not picks:
        return
    picks.sort(key=lambda e: ((e.get("fomo") or {}).get("holders_n", 0), e["score"]), reverse=True)
    e = picks[0]
    if fomo.lookup_holders(state, e["key"], e["chain"], e["address"], log) is not None:
        e["fomo"] = fomo.stats(state, e["key"])


NOW_FIELDS = ("score", "parts", "why", "safety", "verified", "rejects", "warnings", "gates", "fast_gates",
              "tracked_gates", "tracked_call",
              "smart_gates", "project_gates", "early_gates", "quality", "quality_why", "buzz",
              "fresh_gates", "fresh_quality", "fresh_why", "viral_gates", "viral_why",
              "fomo", "x", "biz", "cg_trending", "trending", "cto", "boosts", "socials", "checked")


def rescore_alerts(http, state, cfg, built, results, corpus, cg, budget):
    """Keep score bars, FOMO, buzz and checks current for every coin still in the alerts list."""
    scored = {e["key"]: e for e in results}
    for a in state.get("alerts") or []:
        e = scored.get(a["key"])
        if e is None and a["key"] in built:
            e = evaluate(http, state, cfg, built[a["key"]], corpus, cg, budget, "alerts")
        if e:
            a["now"] = {k: e.get(k) for k in NOW_FIELDS}


def finish_cycle(state, t0, seeds, tokens, results, skipped, sent, fresh_n=0):
    st = state["stats"]
    st["last_cycle"] = {"ts": now(), "seconds": round(now() - t0, 1), "seeds": len(seeds),
                        "passed_market_filter": len(tokens), "fresh_candidates": fresh_n, "deep_checked": len(results), "alerts": sent,
                        "skipped": skipped, "watching": len(state["watch"]),
                        "chains": sorted({s["chain"] for s in seeds.values()})}
    st["cycles"] = st.get("cycles", 0) + 1
    log(f"cycle: {len(seeds)} seen ({len(state['watch'])} in watch pool), {len(tokens)} pass market filter, "
        f"{fresh_n} fresh launches, {len(results)} scored, {sent} alerts "
        f"({now() - t0:.0f}s)")
    return results


def merge_board(state, results):
    t = now()
    board = {e["key"]: e for e in state.get("board", []) if t - e.get("checked", 0) < 6 * 3600}
    rejected = {e["key"]: e for e in state.get("rejected", []) if t - e.get("checked", 0) < 6 * 3600}
    for e in results:
        if e["rejects"]:
            rejected[e["key"]] = e
            board.pop(e["key"], None)
        else:
            board[e["key"]] = e
            rejected.pop(e["key"], None)
    state["board"] = sorted(board.values(), key=lambda e: e["score"], reverse=True)[:80]
    state["rejected"] = sorted(rejected.values(), key=lambda e: e.get("checked", 0), reverse=True)[:40]


# --------------------------------------------------------------------------- site

def refresh_alerts(http, state):
    """Every ~10 minutes: update alerted coins' market cap; drop alerts for coins that went to ~zero.
    Dropped coins stay in `alerted`, so they are never alerted again."""
    if now() - state.get("alerts_refreshed", 0) < 600 or not state["alerts"]:
        return
    state["alerts_refreshed"] = now()
    by_chain = {}
    for a in state["alerts"]:
        by_chain.setdefault(a["chain"], []).append(a)
    best = {}
    for chain, items in by_chain.items():
        addrs = [a["address"] for a in items]
        for i in range(0, len(addrs), 30):
            data = http.get_json(f"https://api.dexscreener.com/tokens/v1/{chain}/{','.join(addrs[i:i + 30])}")
            if not isinstance(data, list):
                continue
            for p in data:
                k = token_key(chain, (p.get("baseToken") or {}).get("address"))
                if k not in best or fnum((p.get("liquidity") or {}).get("usd")) > fnum((best[k].get("liquidity") or {}).get("usd")):
                    best[k] = p
    keep = []
    for a in state["alerts"]:
        p = best.get(a["key"])
        if p is None:
            keep.append(a)  # no data this time: keep, try again later
            continue
        mc = fnum(p.get("marketCap")) or fnum(p.get("fdv"))
        liq = fnum((p.get("liquidity") or {}).get("usd"))
        a["now_mcap"], a["now_liq"] = mc, liq
        tx = p.get("txns") or {}
        created = p.get("pairCreatedAt")
        a["live"] = {"ts": now(), "mcap": mc, "liq": liq, "price": fnum(p.get("priceUsd")),
                     "vol": {k: fnum((p.get("volume") or {}).get(k)) for k in ("m5", "h1", "h6", "h24")},
                     "pc": {k: fnum((p.get("priceChange") or {}).get(k)) for k in ("m5", "h1", "h6", "h24")},
                     "buys_h1": int(fnum((tx.get("h1") or {}).get("buys"))),
                     "sells_h1": int(fnum((tx.get("h1") or {}).get("sells"))),
                     "age_h": hours_since_ms(created) if created else None}
        a["peak_mcap"] = max(a.get("peak_mcap") or 0, mc, a.get("mcap") or 0)
        curve = (p.get("dexId") or "").replace("-", "") in CURVE_DEXES
        if (a.get("mcap") and mc < a["mcap"] * 0.10) or (liq < 1000 and not curve):
            log(f"  removed crashed alert ${a['symbol']} (MC {fmt_usd(mc)} vs {fmt_usd(a.get('mcap'))} at alert)")
            state.setdefault("stats", {}).setdefault("removed_crashed", 0)
            state["stats"]["removed_crashed"] += 1
            continue
        keep.append(a)
    state["alerts"] = keep


def publish_alerts(state):
    """Push state/alerts.json right away, so the dashboard shows a new alert within a minute instead of
    after the run (~13 min). Only on GitHub Actions; failures are harmless (the end-of-run step retries)."""
    save_state(state)
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    git = ["git", "-c", "user.name=gemradar-bot", "-c", "user.email=actions@users.noreply.github.com"]
    try:
        subprocess.run(git + ["add", str(ALERTS_FILE)], cwd=ROOT, timeout=30, check=True, capture_output=True)
        if subprocess.run(git + ["diff", "--cached", "--quiet"], cwd=ROOT, timeout=30).returncode == 0:
            return
        subprocess.run(git + ["commit", "-q", "-m", "New GemRadar alert"], cwd=ROOT, timeout=30, check=True,
                       capture_output=True)
        subprocess.run(git + ["pull", "--rebase", "--autostash", "-q"], cwd=ROOT, timeout=60, capture_output=True)
        subprocess.run(git + ["push", "-q"], cwd=ROOT, timeout=60, check=True, capture_output=True)
        log("  alert published to the dashboard")
    except Exception as e:
        log(f"  alert publish skipped ({type(e).__name__}); dashboard updates at the end of the run")


NEEDED_VERSIONS = {"fomo.py": (fomo, 9), "fomo_chain.py": (fomo_chain, 2), "wallet_watch.py": (wallet_watch, 1),
                   "evm_watch.py": (evm_watch, 2), "elysium_safety.py": (elysium_safety, 1)}


def outdated_files():
    return [name for name, (mod, ver) in NEEDED_VERSIONS.items() if getattr(mod, "VERSION", 0) < ver]


def report_failure(state, error):
    """Scans that keep failing would otherwise be silent. After 3 failed scans in a row, send one ntfy
    warning (max once a day) so a missing or outdated file is noticed quickly."""
    st = state["stats"]
    st["failed_cycles"] = st.get("failed_cycles", 0) + 1
    st["last_error"] = f"{type(error).__name__}: {error}"[:200]
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if st["failed_cycles"] >= 3 and st.get("error_notified") != day:
        if push("⚠️ GemRadar has a problem",
                f"Scans are failing: {st['last_error']}. Most likely a file was not uploaded or is outdated. "
                "Re-upload all files from the latest update.", click=os.environ.get("DASHBOARD_URL") or None,
                tags=["warning"], priority=4):
            st["error_notified"] = day


def heartbeat(state):
    """Change state/alerts.json once a week so GitHub never pauses the schedule for inactivity (60 days)."""
    week = datetime.now(timezone.utc).strftime("%G-W%V")
    if state.get("heartbeat") != week:
        state["heartbeat"] = week


def write_site(state, cfg):
    SITE_DIR.mkdir(parents=True, exist_ok=True)
    for name in WEB_FILES:
        if (ROOT / name).exists():
            shutil.copy2(ROOT / name, SITE_DIR / name)
    data = {"updated": now(), "config": {k: cfg[k] for k in ("alert_min_score", "max_alerts_per_day",
                                                             "gem_max_age_hours", "runner_max_age_hours",
                                                             "min_liquidity_usd")},
            "stats": state["stats"], "alerts": state["alerts"][:60], "board": state["board"],
            "rejected": state["rejected"], "alerts_today": alerts_today(state)}
    (SITE_DIR / "data.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")


# --------------------------------------------------------------------------- main

def main():
    cfg = load_config()
    state = fresh_state(load_state())
    run_s = int(os.environ.get("RUN_SECONDS", "660"))
    cycle_s = int(os.environ.get("CYCLE_SECONDS", "90"))
    http = Http()
    ctx = {}
    if not state.get("welcomed") and os.environ.get("NTFY_TOPIC"):
        if push("✅ GemRadar is live", "You'll get an alert only when a new token scores "
                f"{cfg['alert_min_score']}+ and passes the scam checks (max {cfg['max_alerts_per_day']}/day). "
                "ResellCalendar buys also trigger separate activity notifications regardless of score.",
                click=os.environ.get("DASHBOARD_URL") or None, tags=["satellite"], priority=3):
            state["welcomed"] = True
    old = outdated_files()
    if old:
        log(f"OUTDATED FILES: {', '.join(old)} - upload the latest version")
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if state["stats"].get("outdated_notified") != day and push(
                "⚠️ GemRadar: file out of date",
                f"Upload the latest {', '.join(old)} to your repository. Until then scans may fail.",
                click=os.environ.get("DASHBOARD_URL") or None, tags=["warning"], priority=4):
            state["stats"]["outdated_notified"] = day
    ctx["rpc"] = fomo_chain.Rpc(log)
    stream = fomo.FomoStream(log)
    stream.start()
    time.sleep(8 if stream.available else 0)  # let the replay of the last ~15 minutes arrive
    start = now()
    while True:
        c0 = now()
        try:
            n = fomo.absorb(state, stream.drain())
            notify_fomo_buys(state)
            fomo.refresh(state, log)
            log(f"FOMO: {n} new trades, {len(state.get('fomo', {}))} coins traded in 24h"
                f"{'' if stream.connected else ' (stream offline)'}")
            scan_cycle(http, state, cfg, ctx)
            refresh_alerts(http, state)
            heartbeat(state)
            state["stats"]["failed_cycles"] = 0
        except Exception as e:  # one bad cycle must not kill the run
            import traceback
            traceback.print_exc()
            log(f"cycle failed: {e}")
            report_failure(state, e)
        prune_state(state, cfg)
        state["stats"]["api_calls"] = http.calls
        save_state(state)
        write_site(state, cfg)
        if now() - start + cycle_s + 60 > run_s:
            break
        time.sleep(max(5, cycle_s - (now() - c0)))
    stream.close()
    fomo.absorb(state, stream.drain())
    notify_fomo_buys(state)
    save_state(state)
    log(f"run finished after {now() - start:.0f}s; calls: {http.calls}")


if __name__ == "__main__":
    sys.exit(main())

# GemRadar

Free early-token radar for every chain. Runs on GitHub Actions, pushes alerts to the ntfy app on
your iPhone, and publishes a dashboard on GitHub Pages.

## What it does

- **Direct Solana wallet watch:** polls 0xsneakky's verified trading wallet
  `FfztZq1outrYfyYbKw5P4LGo4xUc4XYEdf7o91UdS7qu` before market discovery on each active scan.
  It recognizes swaps on Pump/PumpSwap, Raydium, Meteora and Orca, including inner routed calls,
  from confirmed token balance changes. Small buys can enter the same filtered trader-call lane
  without the FOMO feed's roughly $3k position threshold. Transfers, airdrops, LP deposits and
  failed transactions do not trigger raw activity notifications. Every quality check still applies.
  The actual Fiona buy on 19 Nov at 21:02:32 UTC is included as a reduced public regression fixture.
  The signer shown in some FOMO trade records is not the trading wallet; the configured address
  was resolved through FOMO's verified-wallet endpoint and checked against the actual transaction.
  Cursor, pending transactions and deduplication survive Actions cache restores. Bootstrap/recovery
  considers the last 2 hours by default. Null transactions retry; incomplete wallet history blocks
  the additional trader-call lane until it catches up. Older signals still expire normally.
  Uses the public Solana RPC without a key or paid FOMO requests. Wallet polling gets up to
  `wallet_rpc_calls_per_cycle` calls (default 8) within the existing shared 16-call cycle budget.
  `SOLANA_RPC_URL` can override the public endpoint in the runner environment if needed.
  Set `wallet_watch: false` to disable it, or edit `tracked_solana_wallets` and `tracked_traders`.
  Coverage is limited to the configured Solana wallet and recognized swap programs; other wallets,
  chains, unsupported instructions, RPC delays and Actions downtime can still miss or delay activity.
  Polling is about every 90 seconds while a run is active, plus scan/RPC processing time, not instant.
- **Filtered trader calls (👀):** watches `0xsneakky` and `31337___` by default and prioritizes recent buys for
  checks. It never sends a notification just because he bought. The additional lane requires
  verified scam checks and score 40+, with no mandatory coin age or observation wait by default,
  $8k+ liquidity, $10k-$1M market cap, 100+ holders, top 10 <=30%, biggest wallet <=8%,
  dev <=5%, same-size clusters <=12%, and supporting demand (another FOMO buyer without a later
  observed sell, or 25 distinct hourly buyers). Also requires 40+ hourly buys, buys >=1.2x sells,
  the normal volume floor, 5m change -10% to +40%, no more than 1.5x the
  first observed market cap, <=25% drawdown and <=15% liquidity loss. A sell observed from him
  cancels that signal; a new buy after it starts a new quote baseline. Signals expire after
  2 hours from the first buy, even if he tops up. Max 3 alerts/day per trader, 1/scan, with normal global
  caps and coin deduplication. Other lanes remain eligible on their own criteria.
  Configure `tracked_traders`, `tracked_lane` and the other `tracked_*` settings in config.json.
  The feed is partial: no observed sell is not proof he still holds; unknown fill sizes are
  never used as conviction. First observed market cap is not his execution market cap.
  Audits of actual checks are kept in the Actions cache for 7 days (max 5,000 observations).
  Older alerts cannot be backtested exactly without the original buys and safety/market snapshots.
  A fast launch can pass even with a large first-hour gain. Alerts can fire on the first scan
  after the buy is received and the checks pass; feed delays, scan duration and Actions gaps
  still affect delivery. These checks filter observable risks and demand, not future returns.
- **ResellCalendar buys:** one separate ntfy notification per coin (chain and contract) bought by ResellCalendar
  observed in the FOMO trade feed, with coin, chain, buy amount, UTC trade time, contract and chart.
  These activity notifications bypass score, age, scam checks, quiet hours and normal coin alert
  caps. They are not safety endorsements. Replayed trades are deduplicated across runs; failed
  pushes are retried. Further buys of the same coin do not trigger another notification, even
  across scanner runs. Different contracts remain separate even with the same symbol. Normal scored
  alerts for that coin remain eligible. Coverage depends on the feed: it reports large trades,
  and GitHub Actions schedule gaps can miss events beyond its roughly 15-minute replay window.
- Scans new and trending pools on all chains indexed by GeckoTerminal, plus DexScreener's new
  profiles, boosts and community takeovers, about every 90 seconds while a run is active.
- Remembers each launch (the watch pool) and re-checks it: dead coins are dropped, active ones are
  followed for up to 30 days, so it alerts
  when a coin starts gaining traction instead of at its first second.
- Scam checks: honeypot, buy/sell tax, mint/freeze authority, dev wallet, top-10 wallets, single
  whale, linked insider wallets (bubblemap-style clusters from RugCheck), bundles (trench.bot when
  online), same-size wallet clusters, liquidity lock, serial-rugger developer.
- Hype: X account followers (via fxtwitter), website/Telegram, DexScreener boosts and takeovers,
  GeckoTerminal and CoinGecko trending, 4chan /biz/ mentions.
- Staying power: never alerts on coins younger than 6 hours. A coin must have been watched for
  3+ hours, be no more than 45% below its peak, still trade actively, and not lose liquidity,
  market cap or holders over 3 hours. Holders growing faster than real buys (bot/airdrop wallets)
  blocks the alert.
- FOMO meter (0-100): volume speeding up, buyers outnumbering sellers, repeated trending, steady
  new holders, CoinGecko trending, X followers.
- FOMO app (fomo.family) via the unofficial fomoapi.io: live feed of FOMO traders' large buys and
  sells (free, no key), FOMO trending board (free key, `FOMO_API_KEY` secret, checked hourly).
  FOMO buys add up to 15 points. FOMO fast lane: a young coin bought by 3+ FOMO traders within 2
  hours (or top 20 on FOMO trending) alerts early as 🔥 if all scam checks pass, FOMO traders
  aren't selling, it hasn't crashed and its holders aren't bots.
- 🐋 Smart money: alerts before the move on low caps (max $1M) when at least one trader from FOMO's
  top-150 leaderboard holds the coin, FOMO traders are buying more than selling, and it hasn't risen
  more than 2.5x since FOMO traders were first seen in it. Every scam
  check still applies. FOMO trades are remembered for 7 days; with a free `FOMO_API_KEY` GemRadar also
  reads the leaderboard (daily), FOMO's trending and graduated coins (every 4h) and "which FOMO
  traders hold this coin" (15 lookups a day), capped at 900 of the 1,000 free calls a month.
- 🧩 Early project: real projects (website, own X account made before the coin, GeckoTerminal
  score, CoinGecko listing, tech theme or new chain) with at least one FOMO holder, under $1.5M,
  forming a base (+15% above the 24h low, not dumping) but not spiking yet. Based on what PAID,
  FLOAT, Elysion Pad, FOBO, TORCH and CASHCAT looked like before their 11x-61x runs.
- 🚀 Early launch: 1-6h old coins that are clearly real projects (score 6+/14) with clean wallets,
  deep liquidity, organic demand and holding their gains, under $5M. In a price replay it would have
  caught CLAUDIA at $203k (57x to peak), PAID at $1.3M (40x), FLOAT at $1.1M (13x) and DOPE at $3.5M
  (9x), and skipped HODL and AMD (both went to ~$2k).
- 🌱 Fresh launch: the really early coins, often under $10k (pump.fun and other bonding curves
  included): 15 min to 24h old, $3k-$150k market cap, with a real founder behind it: the coin's own
  X account (no tweet/community links, no borrowed big accounts), ideally made a week+ before the
  coin, plus followers, website, Telegram, description, tech theme, paid DexScreener profile or FOMO
  buyers (6+/12). Every scam check still applies (incl. serial-rugger devs), plus 40+ holders,
  clean wallets (top 10 ≤30%, biggest ≤8%, dev ≤5%, bundles ≤12%), 25+ buys an hour on both sides
  and holding up (max 40% below its peak). Max 4 a day, 1 per scan. Lottery tickets: size small.
- 📣 Viral meme: the coin's own X account gains followers fast (1,000+, ~150+/day on an account under
  60 days, or +15% in 24h measured by GemRadar) while the coin is still $20k-$1.5M, 6h-21d old and
  before its spike. 300+ holders, top 10 ≤30%, every scam check, not losing market cap, liquidity or
  holders over 3h. Quiet coins skip the volume filter here (Ni Hao Cat traded ~$50k/day at
  $130k-$500k for two weeks before running to $20M+). Max 3 a day, 1 per scan.
- 💎/🏆 don't alert on a spike (max +100% in 1h, +200% in 6h).
- FOMO trades of any size on Solana, read for free from the public blockchain: every FOMO-app trade
  is signed by one FOMO wallet (identified by Bitquery, not confirmed by FOMO). GemRadar keeps 12
  hours of that wallet's transaction IDs and matches them against a coin's own recent transactions,
  so it sees which FOMO wallets bought and still hold, even small and quiet buys. Max 16 paced calls
  per cycle to the free Solana RPC.
- Sends an alert only if the coin passes **every** scam and staying-power check and scores at least
  `alert_min_score` (default 65/100). Max `max_alerts_per_day` (default 40, never above 60).
- Alerts for coins that crash below 10% of their alert market cap are removed automatically
  (they are never alerted again).

## Setup on iPhone (one time, ~10 minutes)

1. **ntfy:** in the ntfy app tap **+**, subscribe to a new private topic (for example the one
   suggested in the chat). Use a different topic from Stcks.
2. **Create the repository:** on github.com tap **+ → New repository**, name it `GemRadar`,
   choose **Public** (required for free Pages and unlimited Actions minutes), tick
   **Add a README**, then **Create repository**.
3. **Upload the files:** **Add file → Upload files**, select every file from this folder except
   `radar-workflow.txt` and `README.md` (optional), then **Commit changes**.
4. **Workflow:** **Add file → Create new file**. Name it exactly `.github/workflows/radar.yml`.
   Paste everything from `radar-workflow.txt`, then **Commit changes**.
5. **Secret:** **Settings → Secrets and variables → Actions → New repository secret**.
   Name `NTFY_TOPIC`, value = your topic name.
6. **Pages:** **Settings → Pages → Source: GitHub Actions**.
7. **Start:** **Actions → GemRadar scan → Run workflow**. After about 13 minutes you get a
   "GemRadar is live" notification. Open `https://<your-username>.github.io/GemRadar/` in Safari,
   tap **Share → Add to Home Screen**.

After that it scans almost continuously: each run lasts ~29 minutes and queues the next one
(set the repository variable `CONTINUOUS_SCAN` to `false` to fall back to the hourly-ish cron).

## Tuning

Edit `config.json` on GitHub and commit. Useful settings:

| Setting | Default | Meaning |
|---|---|---|
| `alert_min_score` | 65 | Higher = fewer, stronger alerts |
| `max_alerts_per_day` | 40 | Daily cap; the code never sends more than 60 (ntfy free limit is 250) |
| `min_alert_age_hours` | 6 | Never alert on coins younger than this |
| `max_drawdown_pct` | 45 | Max % below its peak |
| `fomo_fast_lane` | true | Early 🔥 alerts for young coins with FOMO-app hype |
| `fomo_fast_min_buyers` | 3 | FOMO traders needed within 2h for the fast lane |
| `smart_money_lane` | true | 🐋 alerts when FOMO traders already hold a coin before it runs |
| `smart_min_top_traders` | 1 | Top-150 FOMO traders that must hold it (needs the free `FOMO_API_KEY`) |
| `smart_min_holders` | 2 | Named FOMO traders/wallets holding in total (or 2+ top traders) |
| `smart_max_runup_6h_pct` | 100 | No 🐋 alert once it already rose this much in 6h |
| `smart_min_fresh_buyers` | 2 | FOMO traders that must have bought in the last 24h (and more buyers than sellers) |
| `smart_max_age_hours` | 336 | 🐋 only for coins up to 14 days old |
| `smart_max_mcap_usd` | 1000000 | 🐋 only below this market cap |
| `smart_max_rise_since_spotted` | 2.5 | No 🐋 once it rose more than this since FOMO traders were first seen in it |
| `smart_max_per_day` | 5 | Max 🐋 alerts per day (and 1 per scan) |
| `project_lane` | true | 🧩 alerts for real projects forming a base |
| `project_min_quality` | 5 | Project quality needed (0-14) |
| `project_max_mcap_usd` | 1500000 | 🧩 only below this market cap |
| `project_min_recovery_pct` | 15 | Must be this much above its 24h low |
| `project_max_per_day` | 3 | Max 🧩 alerts per day |
| `new_chains` / `tech_keywords` | lists | Chains and words that count as new-chain / tech theme |
| `max_runup_1h_pct` / `max_runup_6h_pct` | 100 / 200 | No 💎/🏆 alert on a spike |
| `early_lane` | true | 🚀 alerts for 1-6h old real projects |
| `early_min_quality` | 6 | Project score needed for 🚀 |
| `early_max_mcap_usd` | 5000000 | 🚀 only below this market cap |
| `early_max_per_day` | 3 | Max 🚀 alerts per day |
| `fresh_lane` | true | 🌱 alerts for brand-new tiny-cap coins with a real founder |
| `fresh_min_mcap_usd` / `fresh_max_mcap_usd` | 3000 / 150000 | 🌱 market cap range |
| `fresh_max_age_hours` | 24 | 🌱 only for coins up to this age (and 15+ min old) |
| `fresh_min_quality` | 6 | Founder/project signals needed (0-12); higher = fewer 🌱 |
| `fresh_min_holders` / `fresh_min_buys_1h` | 40 / 25 | Minimum holders and buys in the last hour |
| `fresh_max_per_day` | 4 | Max 🌱 alerts per day (and 1 per scan) |
| `viral_lane` | true | 📣 alerts for memes whose X community grows fast |
| `viral_min_followers` / `viral_min_followers_per_day` | 1000 / 150 | X followers needed and how fast |
| `viral_max_mcap_usd` | 1500000 | 📣 only below this market cap |
| `viral_max_per_day` | 3 | Max 📣 alerts per day (and 1 per scan) |
| `min_liquidity_usd` | 12000 | Ignore coins with less liquidity |
| `max_mcap_usd` | 50000000 | Ignore coins above this market cap |
| `chains_only` | `[]` | e.g. `["solana", "base"]` to restrict |
| `quiet_hours_utc` | `[]` | e.g. `[0,1,2,3,4,5]`: only 85+ alerts at night |

## Limits

- X's own API isn't free. Hype from X = the coin's account followers and age, plus a button that
  opens live X posts about the ticker.
- Safety can be checked on Solana, Tron and about 40 EVM chains (incl. Ethereum, Base, BSC,
  Robinhood). Coins on other chains (TON, Sui, …) show on the dashboard but are never alerted.
- trench.bot (Solana bundles) is a free unofficial service that is often offline; the
  same-size-wallet bundle check always runs.
- GitHub can start scheduled runs late, so alerts arrive within minutes, not seconds.
- Not financial advice. Passing the checks lowers scam risk; it does not remove it.

## Always free

| Service | Free limit | GemRadar uses |
|---|---|---|
| GitHub Actions (public repo) | unlimited minutes | back-to-back ~30 min runs |
| GitHub Pages | 100 GB/month, ~10 deploys/hour | ~2 deploys/hour, tiny page |
| GitHub cache | 10 GB, old entries auto-deleted | ~1 MB per run |
| ntfy.sh | 250 messages/day | max 60/day (hard-coded) |
| GeckoTerminal | 30 calls/min | max 15/min |
| DexScreener | 60-300 calls/min | well below |
| GoPlus | free tier | max 15 checks per 90 s |
| Solana public RPC | free, rate-limited | max 16 calls per ~90 s, pauses 2 min on 429 |
| fomoapi.io | live feed free; 1,000 REST calls/month | max 29/day and 900/month (hard-coded); stops for a day on 401/402/429 |

No service has a payment card attached, so nothing can ever be billed. state/alerts.json is
updated at least weekly so GitHub never pauses the schedule for inactivity.

## Direct EVM watch and Elysium checks

Upload `evm_watch.py` and `elysium_safety.py` beside `radar.py`, together with
`fomo.py` v9 and the supplied config. These are local Python modules; requirements
are unchanged. Alert titles include the trader, e.g. `31337___ alert: $TOKEN` or
`0xsneakky alert: $TOKEN`. The $10k market-cap and $8k liquidity limits are inclusive;
score 40+, verified safety and the other trader-call checks still apply.

EVM watch reads the configured wallet on Robinhood (4663), Base (8453), and
Elysium (99901), not the older chain also named Elysium (1339). It recognizes
successful wallet-signed Uniswap V2/V3-compatible swaps, including routed ERC-20
transfers. Transfer-only transactions and unsupported swap formats do not produce
signals. The FOMO feed remains a separate source. USD fill amounts stay unknown.

The watcher rotates one wallet/chain per scan with up to `evm_rpc_calls_per_cycle`
requests (default 8; minimum 7). Bootstrap covers the last `evm_bootstrap_blocks`
(default 2,000), not guaranteed to cover two hours. Cursors, pending receipts and
seen transactions persist in the Actions cache. History or RPC failures block
that wallet's additional trader-call lane until it catches up; coverage expires
after ten minutes. It waits six blocks before reading receipts; deeper chain
reorganizations can still affect observations. Optional environment overrides:
`BASE_RPC_URL`, `ROBINHOOD_RPC_URL`, and `ELYSIUM_RPC_URL`.

Elysium checks require matching RPC supply, verified explorer source/ABI and
holder data. Unknown writable functions and upgradeable proxies produce hard
rejects. Missing data returns unverified. These checks do not simulate a sale,
measure tax, or prove that verified source is safe. Unknown contracts may be
rejected conservatively. `ELYSIUM_EXPLORER_URL` can override the Blockscout API
host. Public endpoint availability and rate limits can delay signals.

Network references: [Robinhood](https://docs.robinhood.com/chain/connecting/),
[Elysium](https://jellysium.com/docs/network-and-wallet),
[JSON-RPC](https://ethereum.org/en/developers/docs/apis/json-rpc/),
[Blockscout](https://github.com/blockscout/blockscout-api-v2-swagger).

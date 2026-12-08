# Long Tail Hackathon — Trading Screener Build Spec

Owner: Lance McGowan (Superteam Earn, theacscreators@gmail.com)
Event: Long Tail — CoinGecko API Hackathon on Solana (Superteam Earn)
Track: Trading & Financial Markets
Deadline: submit by Mon Dec 14, 2026 (hard deadline Tue Dec 15, 23:59 UTC = 3:59 PM PT)
Build model: hybrid — Saitama owns spec, engine, integration, verification, submission. Gemini Pro (theacscreators@gmail.com) generates bulk pieces from this spec; every Gemini output is verified before it ships.

## Product

A public Solana long-tail screener running Lance's Diamond-callout methodology:
Stoch RSI computed (never read off charts) from CoinGecko price history, scored on a
5-criteria scorecard, with a verifiable decision log.

## Data contract (all components speak this shape)

GET /api/screener returns:
{
  "generated_at": "<ISO timestamp>",
  "source": "CoinGecko API",
  "coins": [
    {
      "symbol": "VIRTUAL", "name": "Virtuals Protocol",
      "address": "0x0b3e328455c4059eeb9e3f84b5543f74e24e7e1b", "chain": "base",
      "price": 0.3543, "change_24h_pct": -2.13,
      "daily":  { "k": 87.55, "d": 72.78 },
      "weekly": { "k": 0.00, "d": 0.00, "last_closed_k": 0.00, "last_closed_d": 1.30 },
      "criteria": { "oversold": false, "weekly_zero": true, "daily_zero": false,
                    "red_day": true, "divergence": true },
      "score": 3, "rating": "Lean Buy",
      "tier": "minor",
      "divergence": { "flag": "confirmed", "gap": 56.29 }
    }
  ],
  "log": [
    { "ts": "<ISO>", "symbol": "VIRTUAL", "event": "score_change",
      "from": 2, "to": 3, "snapshot": { "price": 0.3543, "daily_k": 87.55,
      "daily_d": 72.78, "weekly_k": 0.00, "weekly_d": 0.00 } }
  ]
}

## Engine rules (NON-NEGOTIABLE — must match production stoch_cg.py exactly)

- RSI 14, Wilder smoothing. Stochastic 14 on RSI. %K = SMA 3 of raw stoch. %D = SMA 3 of %K.
- Daily series: 365 days of CoinGecko daily prices by contract address (coin-id fallback per token).
- Weekly series: Monday-start resample of daily closes (~53 closes). Report partial (current
  week) AND last-closed values.
- Headline values = current partial candle.
- Zero hit: %K == 0.00 OR %D == 0.00 on either source for that timeframe.
  Tiers: minor = zero on ONE timeframe; buy signal = zero on BOTH; major = %K AND %D both
  0.00 on BOTH.
- Scorecard (5 criteria, cleaned up Dec 4, 2026): (1) oversold = daily %K < 20; (2) weekly
  zero hit; (3) daily zero hit; (4) red day (24h change < 0); (5) bullish divergence flagged.
  (Replaced the original criterion 2, "zero hit on either timeframe," which double-counted a
  daily zero alongside criterion 3. Each criterion is now one distinct fact.)
  Ratings: 5 Strong Buy, 4 Buy, 3 Lean Buy, 2 Hold, 1 Watch, 0 No Signal.
- Bullish divergence: price lower low vs prior swing low while %K makes a higher low
  (swing low = low below 2 candles each side). "forming" if latest low is the partial
  candle, else "confirmed". Close-based for coins routed that way in stoch_cg.py.
- NEVER hand-roll this math in new code. Port the verified functions from
  ~/workspace/goals/acs-pipeline-kickoff-reminder-sun-4-15-pm/hidden_files/stoch_cg.py
  verbatim (get, rsi_wilder, stoch_rsi, rv, pack, fetch_chart, divergence_closes).

## Ground truth (computed Dec 1, 2026 ~10:47 PM PT with the production functions)

Stable anchors (final weekly closes — must reproduce within ±0.05 at any later date):
- VIRTUAL weekly last-closed (week of Nov 23): %K 0.00, %D 1.30
- MORPHO weekly last-closed (week of Nov 23): %K 0.80, %D 3.65
Point-in-time values (Dec 1 partials, will drift): VIRTUAL daily 87.55/72.78, weekly
partial 0.00/0.00, price $0.3543, divergence confirmed gap 56.29; MORPHO daily 82.54/74.19,
weekly partial 0.99/0.60, divergence confirmed gap 47.33.

## CoinGecko endpoints

- /coins/markets — universe snapshots (price, 24h change, volume, market cap)
- /coins/{id}/market_chart — 365d daily price history (engine input)
- /coins/{id}/ohlc — chart candles
- /onchain/networks/solana/tokens/{address} + /ohlcv — long-tail tokens by contract address
- /onchain/networks/solana/trending_pools — discovery
- /coins/{id} — token metadata
- API key: hackathon Analyst key (arrives by email to theacscreators@gmail.com after the
  claim). Until it lands, the free public API the production scans already use is fine.
  NEVER commit a key to the repo. .env.example only.

## Stack (chosen for "a judge can run it from the README")

- Backend: Python + FastAPI, serves /api/* and the static frontend. In-memory cache.
- Frontend: vanilla HTML/CSS/JS, no build step. Dark theme, CoinGecko-green accent.
- Decision log: append-only JSON file on the backend, one record per score/tier change.
- Repo must include: README (setup, .env.example, "How CoinGecko API is used",
  "What was built during the hackathon" — honestly declaring the pre-existing private
  methodology/engine being productized), AGENTS.md.

## Plan (Dec 2–15)

- Dec 2: account + API claim; repo scaffold (Gemini); engine port + ground-truth test (Saitama)
- Dec 3: engine verified in repo; endpoint spike: onchain OHLCV for 3 long-tail mints
- Dec 4: data pipeline + caching
- Dec 5: scorecard/tiers/divergence wired; decision log live
- Dec 6: screener UI v1
- Dec 7: coin detail view
- Dec 8: end-to-end run cross-checked against the production 2 PM scan
- Dec 9: live demo deployed; polish
- Dec 10: README + judge-runnable pass from a fresh clone
- Dec 11: buffer; build-in-public X post (@coingecko_api, @superteam)
- Dec 12: 3-minute demo video (screen recording; script by Saitama)
- Dec 13: submission drafted on Superteam; final QA
- Dec 14: SUBMIT
- Dec 15: contingency only (deadline 3:59 PM PT)

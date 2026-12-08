# Long Tail Screener

**Long Tail Screener** is a Stoch RSI trading screener for Solana tokens, running on live CoinGecko data. It screens a 17-coin universe — mostly Solana long-tail tokens, plus ZEC, BTC, ETH, and VIRTUAL (Base) — and for each coin shows:

- **Daily & weekly Stochastic RSI (`%K / %D`)**, computed locally from price history (never read off charts), with the current partial candle as the headline value and last-closed weekly values alongside
- **5-criteria scorecard** (see below), a **score / rating**, and a **signal tier**
- **Current USD price and 24h change**, bullish-divergence state, and a **coin detail view** (click any row)
- **Filters** (All / 3/5+ / Oversold / Weekly zero / Divergence) and a **decision log** of score/tier changes

Built during the hackathon (Dec 1–15, 2026) for the **Long Tail — CoinGecko API Hackathon on Solana** (Superteam Earn, Trading & Financial Markets track). See `SPEC.md` for the full build spec and data contract.

## Setup

1. Create and activate a Python 3.10+ virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
   (`requirements.txt` lists the project's only third-party dependencies — `fastapi` and `uvicorn` — which match the backend imports; everything else is Python standard library.)

3. Configure environment variables — copy the example file and add your CoinGecko API key:
   ```bash
   cp .env.example .env
   ```
   Then edit `.env` so it contains your own key:
   ```
   COINGECKO_API_KEY=your_coingecko_api_key_here
   ```
   The backend reads the key from `.env` at startup and sends it to the CoinGecko Pro API as the `x-cg-pro-api-key` header. Never commit a real key — `.env` is git-ignored and only `.env.example` (placeholder only) belongs in the repo.

4. Run the app from the project root:
   ```bash
   ./.venv/bin/python -m uvicorn backend.app:app --port 8123
   ```
   (Equivalently, with the virtual environment activated: `python -m uvicorn backend.app:app --port 8123`.)

5. Open `http://localhost:8123` in your browser. The FastAPI backend serves both the API and the static vanilla frontend — no frontend build step is required.

The first load builds the screener live from CoinGecko, which can take a little while for all 17 coins; results are then cached in memory for 10 minutes, with a background refresh after that.

### API Endpoints

- `GET /api/screener` — the full screener payload: `generated_at`, `source`, the `coins` array, and the decision `log`
- `GET /api/coin/{symbol}` — one coin's full record (e.g., `/api/coin/SOL`); 404 for symbols outside the universe
- `GET /api/log` — the decision log entries on their own

## How CoinGecko API is used

All market data comes from the **CoinGecko Pro API** (`https://pro-api.coingecko.com/api/v3`), authenticated with the key from `.env`:

1. **Price history by contract address (`market_chart`)** — for each token, the engine fetches 365 days of daily prices via the contract-address route (`/coins/{platform}/contract/{address}/market_chart`). Tokens that CoinGecko routes by coin ID instead — **BTC, ETH, HYPE, and VIRTUAL** — use the coin-ID fallback (`/coins/{id}/market_chart`).
2. **Stoch RSI is computed locally** from that 365-day daily price series — CoinGecko supplies the prices; the indicator math (below) runs in `engine/stoch_engine.py`. The **weekly** series is resampled locally from the daily closes, Monday-start (about 53 weekly closes), and both the current partial week and the last closed week are reported.
3. **24h change** — computed from a second, short `market_chart` fetch (hourly series, `days=2`): the latest price is compared with the price closest to 24 hours earlier.
4. **Token names** — resolved from CoinGecko token metadata by contract address (or by coin ID on the fallback route).
5. **Mock fallback only on total API failure** — per-coin failures degrade to a null-values entry for that coin; the bundled `data/mock.json` fixture is served, clearly labeled `"CoinGecko API (mock fallback)"`, only if the live build fails for every coin.

## How Solana is used

Tokens are identified by their **Solana contract/mint addresses**, which route every CoinGecko query per token: each coin in the universe is defined as a `(symbol, CoinGecko platform, contract/mint address)` tuple, and the mint address is what the contract-address `market_chart` and metadata requests are keyed on. That is the extent of the Solana integration — there is **no** wallet, payment, or on-chain program integration in this project.

## The scorecard

Each coin is scored on **5 criteria**, one point each:

1. **Oversold** — daily `%K < 20`
2. **Weekly zero** — weekly `%K` or `%D` = `0.00`
3. **Daily zero** — daily `%K` or `%D` = `0.00` on either data source
4. **Red day** — 24h change is negative
5. **Bullish divergence** — a bullish divergence is flagged that day (confirmed or forming)

**Ratings:** 5/5 **Strong Buy** · 4/5 **Buy** · 3/5 **Lean Buy** · 2/5 **Hold** · 1/5 **Watch** · 0/5 **No Signal**

**Signal tiers** (from zero hits):

- **Minor** — a zero hit on one timeframe (daily or weekly)
- **Buy Signal** — a zero hit on both timeframes
- **Major** — `%K` **and** `%D` both `0.00` on both timeframes

A **📌 pinned** marker means `%K` and `%D` are both `0.00` on that timeframe — the stronger form of a zero hit; it adds no extra point.

**Stoch RSI method:** RSI with period 14 and Wilder smoothing → Stochastic with period 14 applied to the RSI → `%K` = 3-period SMA of the raw stochastic RSI → `%D` = 3-period SMA of `%K`.

## What was built during the hackathon (Dec 1–15, 2026)

- **Engine ported from the production scan system** — the verified Stochastic RSI functions behind the owner's live Diamond-callout scans were ported verbatim into `engine/stoch_engine.py` (with a ground-truth test in `engine/test_ground_truth.py`); the backend imports them and never re-implements the math. The scoring methodology itself pre-dates the hackathon; productizing it as a public, judge-runnable app is the hackathon work.
- **Live CoinGecko Pro wiring** — `backend/engine_service.py` points the ported engine at the Pro API (contract-address routing, coin-ID fallback, retries on rate limits), with a 10-minute in-memory cache and the mock fallback described above.
- **17-coin universe** — the Solana long-tail watchlist plus ZEC, BTC, and ETH, each routed by its contract/mint address or coin ID.
- **Scorecard, ratings, and tiers** — the 5-criteria scorecard, 📌 pinned markers, and divergence flags computed per coin on every build.
- **Decision log** — score/tier changes recorded and served at `/api/log` (from `data/decision_log.json` when present; the sample log in `data/mock.json` otherwise).
- **Coin detail view** — a vanilla HTML/CSS/JS frontend (no build step) with the screener table, filters, a per-coin detail panel (price, 24h change, daily/weekly %K/%D including last-closed weekly values, criteria checklist, divergence), and the decision log.

## Attribution

Data provided by [CoinGecko API](https://www.coingecko.com/en/api).

"""Stoch RSI engine — verbatim port of the verified production functions in
stoch_cg.py (~/workspace/goals/acs-pipeline-kickoff-reminder-sun-4-15-pm/hidden_files/).

The functions below (get, rsi_wilder, stoch_rsi, rv, pack, fetch_chart,
divergence_closes) and the head constants (BASE, ID_FALLBACK) are copied
character-for-character from the production file — same math, same constants.
The production module's TOKENS universe and its module-level scan loop are
intentionally NOT included; this module is a library, not a scanner.

Method (unchanged from production): CoinGecko daily prices fetched by contract
address; RSI 14 (Wilder); Stochastic RSI 14 with %K = SMA 3 and %D = SMA 3 of
%K; weekly values are computed by the caller from Monday-start (UTC) resamples
of the daily closes, with the current week partial.
"""

import json, time, urllib.request, urllib.error, datetime

BASE = "https://api.coingecko.com/api/v3"

def get(url):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                time.sleep(10 * (attempt + 1))
                continue
            raise

def rsi_wilder(closes, period=14):
    rsi = [None] * len(closes)
    if len(closes) <= period:
        return rsi
    gains, losses = [], []
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0.0)); losses.append(max(-d, 0.0))
    ag = sum(gains) / period; al = sum(losses) / period
    rsi[period] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(period + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (period - 1) + max(d, 0.0)) / period
        al = (al * (period - 1) + max(-d, 0.0)) / period
        rsi[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return rsi

def stoch_rsi(closes):
    rsi = rsi_wilder(closes)
    stoch = [None] * len(closes)
    for i in range(len(closes)):
        if i - 13 < 0:
            continue
        w = rsi[i - 13: i + 1]
        if any(v is None for v in w):
            continue
        lo, hi = min(w), max(w)
        stoch[i] = 0.0 if hi == lo else (rsi[i] - lo) / (hi - lo) * 100
    def sma(vals, i, n):
        w = vals[i - n + 1: i + 1]
        if any(v is None for v in w):
            return None
        return sum(w) / n
    K = [sma(stoch, i, 3) for i in range(len(closes))]
    D = [sma(K, i, 3) for i in range(len(closes))]
    return rsi, K, D

def rv(vals, i):
    return None if i < 0 or vals[i] is None else round(vals[i], 2)

def pack(closes, K, D, dates, idx):
    return {"date": dates[idx], "close": closes[idx], "K": rv(K, idx), "D": rv(D, idx)}

# HYPE's Solana mint 404s on the contract route (its CoinGecko listing lives under the
# Hyperliquid platform) — fall back to the coin id, verified to return the same series.
ID_FALLBACK = {"HYPE": "hyperliquid", "VIRTUAL": "virtual-protocol", "BTC": "bitcoin", "ETH": "ethereum"}

def fetch_chart(platform, addr, sym, days):
    try:
        data = get(f"{BASE}/coins/{platform}/contract/{addr}/market_chart?vs_currency=usd&days={days}")
        if sym in ID_FALLBACK and not data.get("prices"):
            time.sleep(7)
            return get(f"{BASE}/coins/{ID_FALLBACK[sym]}/market_chart?vs_currency=usd&days={days}")
        return data
    except urllib.error.HTTPError as e:
        if e.code == 404 and sym in ID_FALLBACK:
            time.sleep(7)
            return get(f"{BASE}/coins/{ID_FALLBACK[sym]}/market_chart?vs_currency=usd&days={days}")
        raise

def divergence_closes(closes, K, dates):
    # Bullish divergence on daily CLOSES (CoinGecko carries prices only): price lower low
    # vs prior swing low while Stoch RSI %K makes a higher low. Swing low = close below
    # the 2 closes on each side. Used for the coins stoch_divergence.py doesn't cover.
    n = len(closes)
    swings = [i for i in range(2, n - 2)
              if closes[i] < closes[i - 1] and closes[i] < closes[i - 2]
              and closes[i] < closes[i + 1] and closes[i] < closes[i + 2] and K[i] is not None]
    if len(swings) >= 2:
        a, b = swings[-2], swings[-1]
        if closes[b] < closes[a] and K[b] > K[a]:
            return {"status": "confirmed", "gap": round(K[b] - K[a], 2),
                    "prior": {"date": dates[a], "close": closes[a], "K": round(K[a], 2)},
                    "latest": {"date": dates[b], "close": closes[b], "K": round(K[b], 2)}}
    if swings:
        b = swings[-1]
        last = n - 1
        if K[last] is not None and closes[last] < closes[b] and K[last] > K[b]:
            return {"status": "forming", "gap": round(K[last] - K[b], 2),
                    "prior": {"date": dates[b], "close": closes[b], "K": round(K[b], 2)},
                    "latest": {"date": dates[last], "close": closes[last], "K": round(K[last], 2)}}
    return {"status": None}

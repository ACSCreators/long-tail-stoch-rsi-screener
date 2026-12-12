"""Live engine service layer for the Long Tail screener backend.

Computes the 17-coin watchlist live from the CoinGecko Pro API using the
VERBATIM production Stoch RSI functions in engine/stoch_engine.py (imported,
never re-implemented). The per-coin computation mirrors stoch_cg.py's scan
loop exactly: 365d market_chart by contract address, Monday-start weekly
resample, partial-candle headline values, and the 24h change from the
hourly (days=2) series.

Pro routing: the engine module's BASE/get are pointed at the Pro host with
the x-cg-pro-api-key header at import time (fetch_chart resolves both from
module globals, and its coin-id fallback for HYPE/VIRTUAL keeps working).
The engine file itself is untouched, so engine/test_ground_truth.py still
exercises the free-host port exactly as before.

Caching: screener payload is cached in memory for TTL_SECONDS. A stale
payload is served while a background refresh runs; a cold cache builds
synchronously. Per-coin failures degrade to a null-values entry (and are
logged); only a total failure (every coin) raises, so app.py can fall back
to data/mock.json.
"""

import os
import datetime
import json
import logging
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ENGINE_DIR = ROOT_DIR / "engine"
DATA_DIR = ROOT_DIR / "data"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import stoch_engine  # noqa: E402
from stoch_engine import divergence_closes, pack, stoch_rsi  # noqa: E402

log = logging.getLogger("engine_service")

PRO_BASE = "https://pro-api.coingecko.com/api/v3"
TTL_SECONDS = 600
NAME_TTL_SECONDS = 24 * 3600

# (symbol, CoinGecko platform, contract address) — same universe and routing
# as production stoch_cg.py.
TOKENS = [
    ("HYPE", "solana-ecosystem", "98sMhvDwXj1RQi5c5Mndm3vPe9cBqPrbLaufMXFNMh5g"),
    ("PUMP", "solana-ecosystem", "pumpCmXqMfrsAkQ5r49WcJnRayYRqmXz6ae8H7H9Dfn"),
    ("CARDS", "solana-ecosystem", "CARDSccUMFKoPRZxt5vt3ksUbxEFEcnZ3H2pd3dKxYjp"),
    ("ANSEM", "solana-ecosystem", "9cRCn9rGT8V2imeM2BaKs13yhMEais3ruM3rPvTGpump"),
    ("CATE", "solana-ecosystem", "Ai66LHZG9MCzg1WKdawwqduVAXpNDUuV8M3uyq5ppump"),
    ("SWORDCAT", "solana-ecosystem", "5tCju6YNxHq5zrA6tGndr6F7TK42mpUFmeE31cSFpump"),
    ("ACS", "solana-ecosystem", "5MAYDfq5yxtudAhtfyuMBuHZjgAbaS9tbEyEQYAhDS5y"),
    ("BP", "solana-ecosystem", "BPxxfRCXkUVhig4HS1Lh7kZqV6SPJhzfEk4x6fVBjPCy"),
    ("SOL", "solana-ecosystem", "So11111111111111111111111111111111111111112"),
    ("VIRTUAL", "base", "0x0b3e328455c4059eeb9e3f84b5543f74e24e7e1b"),
    ("KMNO", "solana-ecosystem", "KMNo3nJsBXfcpJTVhZcXLW7RmTwTt4GVFE7suUBo9sS"),
    ("JUP", "solana-ecosystem", "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"),
    ("MET", "solana-ecosystem", "METvsvVRapdj9cFLzq4Tr43xK4tAjQfwX76z3n6mWQL"),
    ("JTO", "solana-ecosystem", "jtojtomepa8beP8AuQc6eXt5FriJwfFMwQx2v2f9mCL"),
    ("PYTH", "solana-ecosystem", "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3"),
    ("MIHAO", "solana-ecosystem", "4CxjZyMNoF1p6eXHXHv1TWpS2X47CuUmLwtGe18spump"),
    ("ZEC", "solana-ecosystem", "A7bdiYdS5GjqGFtxf17ppRHtDKPkkRqbKtR27dxvQXaS"),
    ("BTC", "bitcoin", "0x0000000000000000000000000000000000000000"),
    ("ETH", "ethereum", "0x0000000000000000000000000000000000000000"),
]
CHAIN_BY_PLATFORM = {"solana-ecosystem": "solana", "base": "base"}
RATINGS = {5: "Strong Buy", 4: "Buy", 3: "Lean Buy", 2: "Hold", 1: "Watch", 0: "No Signal"}


def _load_api_key() -> str:
    from_env = os.environ.get("COINGECKO_API_KEY", "").strip()
    if from_env:
        return from_env
    env_path = ROOT_DIR / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("COINGECKO_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("COINGECKO_API_KEY not set (environment or .env)")


API_KEY = _load_api_key()


def _pro_get(url):
    """Same retry semantics as the engine's get(), plus the Pro key header."""
    for attempt in range(4):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "Accept": "application/json",
                    "User-Agent": "Mozilla/5.0",
                    "x-cg-pro-api-key": API_KEY,
                },
            )
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                time.sleep(10 * (attempt + 1))
                continue
            raise


# Point the verbatim engine functions at the Pro host + key. fetch_chart
# looks up BASE and get in the engine module's globals at call time, so the
# coin-id fallback path (HYPE, VIRTUAL) uses the Pro route too.
stoch_engine.BASE = PRO_BASE
stoch_engine.get = _pro_get
fetch_chart = stoch_engine.fetch_chart

_ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"


def _fetch_chart(platform, addr, sym, days):
    """ID-route tokens (BTC/ETH, zero-address placeholders) skip the contract
    route entirely: on the Pro host the zero address resolves to unrelated
    tokens instead of 404ing or returning empty, so production's fallbacks
    never fire there. Everyone else uses the verbatim engine fetch_chart."""
    if addr == _ZERO_ADDRESS and sym in stoch_engine.ID_FALLBACK:
        return stoch_engine.get(
            f"{stoch_engine.BASE}/coins/{stoch_engine.ID_FALLBACK[sym]}/market_chart?vs_currency=usd&days={days}")
    return fetch_chart(platform, addr, sym, days)


# ---------------------------------------------------------------- names ----

_name_cache: dict[str, tuple[str, float]] = {}


def _fetch_name(sym: str, platform: str, addr: str) -> str:
    cached = _name_cache.get(sym)
    if cached and time.time() - cached[1] < NAME_TTL_SECONDS:
        return cached[0]
    name = sym
    try:
        if addr == _ZERO_ADDRESS and sym in stoch_engine.ID_FALLBACK:
            meta = _pro_get(f"{PRO_BASE}/coins/{stoch_engine.ID_FALLBACK[sym]}")
        else:
            meta = _pro_get(f"{PRO_BASE}/coins/{platform}/contract/{addr}")
        name = meta.get("name") or sym
    except urllib.error.HTTPError as e:
        if e.code == 404 and sym in stoch_engine.ID_FALLBACK:
            try:
                meta = _pro_get(f"{PRO_BASE}/coins/{stoch_engine.ID_FALLBACK[sym]}")
                name = meta.get("name") or sym
            except Exception:
                pass
    except Exception:
        pass
    _name_cache[sym] = (name, time.time())
    return name


# ------------------------------------------------------------- computing ----

def _is_zero(v) -> bool:
    return v is not None and v == 0.0


def _compute_coin(sym: str, platform: str, addr: str) -> dict:
    """One coin, computed exactly the way stoch_cg.py's scan loop does it."""
    data = _fetch_chart(platform, addr, sym, 365)
    prices = data["prices"]
    dates = [datetime.datetime.utcfromtimestamp(ms / 1000).strftime("%Y-%m-%d") for ms, _ in prices]
    closes = [float(p) for _, p in prices]
    _, Kd, Dd = stoch_rsi(closes)
    last = len(closes) - 1
    daily_p = pack(closes, Kd, Dd, dates, last)

    # Weekly resample: Monday-start UTC weeks, last close per week, current
    # week partial (verbatim from the production scan loop).
    weeks, order = {}, []
    for dstr, c in zip(dates, closes):
        d = datetime.date.fromisoformat(dstr)
        monday = (d - datetime.timedelta(days=d.weekday())).isoformat()
        if monday not in weeks:
            weeks[monday] = []
            order.append(monday)
        weeks[monday].append(c)
    wcloses = [weeks[k][-1] for k in order]
    _, Kw, Dw = stoch_rsi(wcloses)
    wlast = len(wcloses) - 1
    weekly_p = pack(wcloses, Kw, Dw, order, wlast)
    weekly_lc = pack(wcloses, Kw, Dw, order, wlast - 1) if wlast >= 1 else None

    div = divergence_closes(closes, Kd, dates)

    price = closes[-1]
    h24 = None
    try:
        h = _fetch_chart(platform, addr, sym, 2)["prices"]
        last_ms, last_v = h[-1]
        target = last_ms - 86400000
        prev = min(h, key=lambda x: abs(x[0] - target))
        h24 = round((last_v / prev[1] - 1) * 100, 2)
        price = float(last_v)
    except Exception:
        h24 = None

    dk, dd = daily_p["K"], daily_p["D"]
    if weekly_p["K"] is None or weekly_p["D"] is None:
        weekly = None
        wk = wd = None
    else:
        weekly = {
            "k": weekly_p["K"],
            "d": weekly_p["D"],
            "last_closed_k": weekly_lc["K"] if weekly_lc else None,
            "last_closed_d": weekly_lc["D"] if weekly_lc else None,
        }
        wk, wd = weekly_p["K"], weekly_p["D"]

    daily_zero = _is_zero(dk) or _is_zero(dd)
    weekly_zero = _is_zero(wk) or _is_zero(wd)
    any_zero = daily_zero or weekly_zero
    if daily_zero and weekly_zero:
        tier = "major" if (_is_zero(dk) and _is_zero(dd) and _is_zero(wk) and _is_zero(wd)) else "buy signal"
    elif any_zero:
        tier = "minor"
    else:
        tier = "none"

    div_flag = div.get("status")
    criteria = {
        "oversold": dk is not None and dk < 20,
        "weekly_zero": weekly_zero,
        "daily_zero": daily_zero,
        "red_day": h24 is not None and h24 < 0,
        "divergence": div_flag in ("confirmed", "forming"),
    }
    score = sum(1 for v in criteria.values() if v)
    daily_pinned = _is_zero(dk) and _is_zero(dd)
    weekly_pinned = _is_zero(wk) and _is_zero(wd)

    return {
        "symbol": sym,
        "name": _fetch_name(sym, platform, addr),
        "address": addr,
        "chain": CHAIN_BY_PLATFORM.get(platform, platform),
        "price": price,
        "change_24h_pct": h24,
        "daily": {"k": dk, "d": dd},
        "weekly": weekly,
        "criteria": criteria,
        "score": score,
        "rating": RATINGS[score],
        "tier": tier,
        "daily_pinned": daily_pinned,
        "weekly_pinned": weekly_pinned,
        "divergence": {
            "flag": div_flag if div_flag else "none",
            "gap": div.get("gap", 0) if div_flag else 0,
        },
    }


def _failed_entry(sym: str, platform: str, addr: str) -> dict:
    return {
        "symbol": sym,
        "name": sym,
        "address": addr,
        "chain": CHAIN_BY_PLATFORM.get(platform, platform),
        "price": None,
        "change_24h_pct": None,
        "daily": {"k": None, "d": None},
        "weekly": None,
        "criteria": {
            "oversold": False,
            "weekly_zero": False,
            "daily_zero": False,
            "red_day": False,
            "divergence": False,
        },
        "score": 0,
        "rating": RATINGS[0],
        "tier": "none",
        "daily_pinned": False,
        "weekly_pinned": False,
        "divergence": {"flag": "none", "gap": 0},
    }


def load_log() -> list:
    """Decision log: the live append-only file once it exists (Dec 5 step),
    otherwise the sample entries from mock.json so the UI keeps its shape."""
    live_path = DATA_DIR / "decision_log.json"
    if live_path.exists():
        try:
            entries = json.loads(live_path.read_text(encoding="utf-8"))
            if isinstance(entries, list):
                return entries
        except Exception:
            log.warning("decision_log.json unreadable; falling back to mock log")
    try:
        mock = json.loads((DATA_DIR / "mock.json").read_text(encoding="utf-8"))
        return mock.get("log", [])
    except Exception:
        return []


def build_screener() -> dict:
    coins = []
    failures = 0
    for sym, platform, addr in TOKENS:
        try:
            coins.append(_compute_coin(sym, platform, addr))
        except Exception as e:
            failures += 1
            log.warning("live compute failed for %s: %s", sym, e)
            coins.append(_failed_entry(sym, platform, addr))
        time.sleep(0.25)
    if failures == len(TOKENS):
        raise RuntimeError("live fetch failed for every coin")
    if failures:
        log.warning("live screener built with %d/%d coin failures", failures, len(TOKENS))
    return {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "CoinGecko API (live)",
        "coins": coins,
        "log": load_log(),
    }


# ---------------------------------------------------------------- cache ----

_cache: dict = {"data": None, "built_at": 0.0}
_cache_lock = threading.Lock()
_refresh_lock = threading.Lock()


def _refresh() -> None:
    if not _refresh_lock.acquire(blocking=False):
        return
    try:
        data = build_screener()
        with _cache_lock:
            _cache["data"] = data
            _cache["built_at"] = time.time()
    except Exception:
        log.exception("live screener refresh failed")
    finally:
        _refresh_lock.release()


def get_screener() -> dict:
    """Cached live payload. Raises only when there is no cache at all and
    the live build failed, so the caller can fall back to mock data."""
    with _cache_lock:
        data, built_at = _cache["data"], _cache["built_at"]
    if data is not None:
        if time.time() - built_at >= TTL_SECONDS:
            threading.Thread(target=_refresh, daemon=True).start()
        return data
    _refresh()
    with _cache_lock:
        data = _cache["data"]
    if data is None:
        raise RuntimeError("live screener unavailable")
    return data

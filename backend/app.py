import json
import logging
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend import engine_service  # noqa: E402

DATA_PATH = ROOT_DIR / "data" / "mock.json"
FRONTEND_DIR = ROOT_DIR / "frontend"

log = logging.getLogger("app")

app = FastAPI(title="Long Tail Screener API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def load_mock_data() -> dict[str, Any]:
    if not DATA_PATH.exists():
        raise HTTPException(status_code=500, detail="Mock data file not found")
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail=f"Invalid mock JSON: {exc}") from exc
    # Mark the fallback clearly in the contract's source field.
    data["source"] = "CoinGecko API (mock fallback)"
    return data


def get_data() -> dict[str, Any]:
    """Live computed screener data; mock.json only if the live build fails
    entirely (engine_service raises only when every coin fetch failed)."""
    try:
        return engine_service.get_screener()
    except Exception as exc:
        log.warning("live screener unavailable (%s); serving mock fallback", exc)
        return load_mock_data()


@app.get("/api/screener")
def get_screener() -> dict[str, Any]:
    return get_data()


@app.get("/api/coin/{symbol}")
def get_coin(symbol: str) -> dict[str, Any]:
    data = get_data()
    target = symbol.strip().upper()
    for coin in data.get("coins", []):
        if str(coin.get("symbol", "")).upper() == target:
            return coin
    raise HTTPException(status_code=404, detail=f"Coin '{symbol}' not found")


@app.get("/api/log")
def get_log() -> list[dict[str, Any]]:
    data = get_data()
    return data.get("log", [])


app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

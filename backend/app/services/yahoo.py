"""Yahoo Finance data fetching via yfinance."""

from __future__ import annotations

from datetime import date, datetime
from io import StringIO

import httpx
import pandas as pd
import yfinance as yf
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PriceBar, Stock

_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"


_SP500_SOURCES = [
    # datahub.io-maintained CSV mirror, kept current. Used first because
    # Wikipedia's bot detection 403s cloud datacenter IPs.
    (
        "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv",
        "csv",
    ),
    (
        "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
        "wiki",
    ),
]


def fetch_sp500_symbols() -> list[tuple[str, str, str, str]]:
    """Fetch current S&P 500 constituents. Returns (symbol, name, sector, industry)."""
    last_err: Exception | None = None
    for url, kind in _SP500_SOURCES:
        try:
            resp = httpx.get(url, headers={"User-Agent": _UA}, timeout=30.0, follow_redirects=True)
            resp.raise_for_status()
            if kind == "csv":
                df = pd.read_csv(StringIO(resp.text))
            else:
                df = pd.read_html(StringIO(resp.text))[0]
            out: list[tuple[str, str, str, str]] = []
            for _, row in df.iterrows():
                symbol = str(row["Symbol"]).replace(".", "-")
                name = str(row.get("Security", ""))
                sector = str(row.get("GICS Sector", ""))
                industry = str(row.get("GICS Sub-Industry", ""))
                out.append((symbol, name, sector, industry))
            if out:
                return out
        except Exception as ex:
            last_err = ex
            continue
    raise RuntimeError(f"All S&P 500 sources failed; last error: {last_err}")


def upsert_universe(db: Session, rows: list[tuple[str, str, str, str]]) -> int:
    existing = {s.symbol: s for s in db.execute(select(Stock)).scalars().all()}
    added = 0
    for symbol, name, sector, industry in rows:
        stock = existing.get(symbol)
        if stock:
            stock.name = name
            stock.sector = sector
            stock.industry = industry
        else:
            db.add(Stock(symbol=symbol, name=name, sector=sector, industry=industry))
            added += 1
    db.commit()
    return added


def download_history(symbols: list[str], start: date, end: date | None = None) -> pd.DataFrame:
    """Batch download OHLCV. Returns a wide DataFrame; empty if nothing came back."""
    end_str = end.isoformat() if end else None
    df = yf.download(
        tickers=symbols,
        start=start.isoformat(),
        end=end_str,
        auto_adjust=False,
        progress=False,
        group_by="ticker",
        threads=True,
    )
    return df


def persist_history(db: Session, symbol: str, df: pd.DataFrame) -> int:
    """Insert new bars for a symbol, skipping ones already stored."""
    stock = db.execute(select(Stock).where(Stock.symbol == symbol)).scalar_one_or_none()
    if stock is None:
        stock = Stock(symbol=symbol)
        db.add(stock)
        db.flush()

    existing_dates = {
        d for (d,) in db.execute(
            select(PriceBar.date).where(PriceBar.stock_id == stock.id)
        ).all()
    }

    inserted = 0
    required = ["Open", "High", "Low", "Close", "Adj Close"]
    for ts, row in df.iterrows():
        d = ts.date() if isinstance(ts, (pd.Timestamp, datetime)) else ts
        if d in existing_dates:
            continue
        # Skip rows with any missing OHLC/adj-close (yfinance returns NaN for incomplete days)
        if any(key not in row.index or pd.isna(row[key]) for key in required):
            continue
        try:
            db.add(
                PriceBar(
                    stock_id=stock.id,
                    date=d,
                    open=float(row["Open"]),
                    high=float(row["High"]),
                    low=float(row["Low"]),
                    close=float(row["Close"]),
                    adj_close=float(row["Adj Close"]),
                    volume=int(row["Volume"]) if pd.notna(row.get("Volume")) else 0,
                )
            )
            inserted += 1
        except (ValueError, KeyError):
            continue
    try:
        db.commit()
    except Exception:
        db.rollback()
        return 0
    return inserted


def load_adj_close_matrix(db: Session, symbols: list[str], start: date) -> pd.DataFrame:
    """Load adjusted closes as a wide DataFrame (index=date, columns=symbols)."""
    stocks = db.execute(select(Stock).where(Stock.symbol.in_(symbols))).scalars().all()
    if not stocks:
        return pd.DataFrame()
    id_to_symbol = {s.id: s.symbol for s in stocks}
    bars = db.execute(
        select(PriceBar).where(
            PriceBar.stock_id.in_(list(id_to_symbol.keys())),
            PriceBar.date >= start,
        )
    ).scalars().all()
    if not bars:
        return pd.DataFrame()
    df = pd.DataFrame(
        {"date": [b.date for b in bars],
         "symbol": [id_to_symbol[b.stock_id] for b in bars],
         "adj_close": [b.adj_close for b in bars]}
    )
    wide = df.pivot(index="date", columns="symbol", values="adj_close").sort_index()
    return wide

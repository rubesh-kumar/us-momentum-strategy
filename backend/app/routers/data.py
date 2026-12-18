"""Data ingestion endpoints: S&P 500 universe and historical prices."""

from __future__ import annotations

import threading
from datetime import date, datetime, timedelta

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models import FetchJob, PriceBar, Stock
from app.schemas import DataStatusOut, FetchJobOut
from app.services.yahoo import (
    download_history,
    fetch_sp500_symbols,
    persist_history,
    upsert_universe,
)

router = APIRouter(prefix="/api/data", tags=["data"])

_fetch_thread: threading.Thread | None = None
_fetch_lock = threading.Lock()


@router.get("/status", response_model=DataStatusOut)
def data_status(db: Session = Depends(get_db)):
    universe_count = db.execute(select(func.count()).select_from(Stock)).scalar() or 0
    price_count = db.execute(select(func.count()).select_from(PriceBar)).scalar() or 0
    earliest = db.execute(select(func.min(PriceBar.date))).scalar()
    latest = db.execute(select(func.max(PriceBar.date))).scalar()
    last_job = db.execute(
        select(FetchJob).order_by(FetchJob.started_at.desc())
    ).scalars().first()
    return DataStatusOut(
        universe_count=universe_count,
        price_bars_count=price_count,
        earliest_bar=earliest,
        latest_bar=latest,
        last_fetch=last_job.finished_at if last_job else None,
    )


@router.post("/universe", response_model=dict)
def refresh_universe(db: Session = Depends(get_db)):
    rows = fetch_sp500_symbols()
    added = upsert_universe(db, rows)
    return {"total": len(rows), "newly_added": added}


def _run_price_fetch(start: date, end: date | None):
    db = SessionLocal()
    job = FetchJob(status="running", symbols_count=0)
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        symbols = [s for (s,) in db.execute(select(Stock.symbol)).all()]
        if not symbols:
            raise RuntimeError("No universe loaded. POST /api/data/universe first.")

        batch_size = 50
        total_inserted = 0
        processed = 0
        for i in range(0, len(symbols), batch_size):
            batch = symbols[i : i + batch_size]
            try:
                df = download_history(batch, start, end)
            except Exception as ex:
                job.message = f"Batch {i // batch_size} error: {str(ex)[:200]}"
                db.commit()
                continue
            if df is None or df.empty:
                processed += len(batch)
                continue
            if isinstance(df.columns, pd.MultiIndex):
                for symbol in batch:
                    if symbol not in df.columns.get_level_values(0):
                        continue
                    sub = df[symbol].dropna(how="all")
                    if sub.empty:
                        continue
                    try:
                        total_inserted += persist_history(db, symbol, sub)
                    except Exception:
                        db.rollback()
            else:
                try:
                    total_inserted += persist_history(db, batch[0], df.dropna(how="all"))
                except Exception:
                    db.rollback()
            processed += len(batch)
            job.symbols_count = processed
            job.message = f"Processed {processed}/{len(symbols)}; inserted {total_inserted} bars"
            try:
                db.commit()
            except Exception:
                db.rollback()

        job.status = "done"
        job.symbols_count = len(symbols)
        job.message = f"Done. Inserted {total_inserted} bars."
        job.finished_at = datetime.utcnow()
        db.commit()
    except Exception as e:
        job.status = "failed"
        job.message = str(e)[:500]
        job.finished_at = datetime.utcnow()
        db.commit()
    finally:
        db.close()


@router.post("/prices/fetch", response_model=dict)
def fetch_prices(start: date | None = None, end: date | None = None):
    """Kick off a background-threaded price fetch. Defaults to pulling from mid-2021 to today."""
    global _fetch_thread
    with _fetch_lock:
        if _fetch_thread is not None and _fetch_thread.is_alive():
            raise HTTPException(status_code=409, detail="A fetch is already running.")
        s = start or (date.today() - timedelta(days=365 * 5 + 180))
        _fetch_thread = threading.Thread(target=_run_price_fetch, args=(s, end), daemon=True)
        _fetch_thread.start()
    return {"status": "started", "start": s.isoformat(), "end": end.isoformat() if end else None}


@router.get("/jobs", response_model=list[FetchJobOut])
def list_jobs(db: Session = Depends(get_db)):
    jobs = db.execute(
        select(FetchJob).order_by(FetchJob.started_at.desc()).limit(20)
    ).scalars().all()
    return jobs

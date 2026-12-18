from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import Base, engine
from app.routers import backtest, data, signal, stocks
from app.schemas import HealthOut
from app.services.scheduler import shutdown_scheduler, start_scheduler

VERSION = "0.1.0"


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    start_scheduler()
    yield
    shutdown_scheduler()


app = FastAPI(title="US Momentum Strategy", version=VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stocks.router)
app.include_router(data.router)
app.include_router(backtest.router)
app.include_router(signal.router)


@app.get("/api/health", response_model=HealthOut)
def health():
    return HealthOut(status="ok", version=VERSION)

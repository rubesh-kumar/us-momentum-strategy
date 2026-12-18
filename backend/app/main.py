import logging
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import Base, engine
from app.routers import backtest, data, signal, stocks
from app.schemas import HealthOut
from app.services.scheduler import shutdown_scheduler, start_scheduler

VERSION = "0.1.0"
log = logging.getLogger("uvicorn.error")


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


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    log.error("Unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path)
    log.error("%s", traceback.format_exc())
    origin = request.headers.get("origin")
    headers: dict[str, str] = {}
    if origin and origin in settings.cors_origin_list:
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Credentials"] = "true"
        headers["Vary"] = "Origin"
    return JSONResponse(
        status_code=500,
        content={"error": type(exc).__name__, "detail": str(exc)[:500]},
        headers=headers,
    )

app.include_router(stocks.router)
app.include_router(data.router)
app.include_router(backtest.router)
app.include_router(signal.router)


@app.get("/api/health", response_model=HealthOut)
def health():
    return HealthOut(status="ok", version=VERSION)

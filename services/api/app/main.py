from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import app.models  # noqa: F401  (registers tables on Base.metadata)
from app.api.v1.router import api_router
from app.core.config import settings
from app.db import Base, engine
from app.services.errors import Conflict


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Development convenience only. Replace with Alembic migrations before staging.
    if settings.app_env == "development":
        Base.metadata.create_all(engine)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.app_env != "production" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-factor"],
)

@app.exception_handler(Conflict)
async def conflict_handler(_:Request, exc: Conflict) -> JSONResponse:
    return JSONResponse(
        status_code=409, content={"detail": exc.message, "blockers":exc.blockers}
        )
    
app.include_router(api_router, prefix=settings.api_v1_prefix)
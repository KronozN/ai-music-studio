from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.security import get_token_verifier
from app.services.errors import Conflict, PermissionDenied, Unavailable


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_token_verifier()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.4.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.app_env != "production" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Workspace-Id"],
)


@app.exception_handler(Conflict)
async def conflict_handler(_: Request, exc: Conflict) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": exc.message, "blockers": exc.blockers})


@app.exception_handler(PermissionDenied)
async def permission_denied_handler(_: Request, exc: PermissionDenied) -> JSONResponse:
    return JSONResponse(status_code=403, content={"detail": exc.message})


app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.exception_handler(Unavailable)
async def unavailable_handler(_: Request, exc: Unavailable) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": exc.message})

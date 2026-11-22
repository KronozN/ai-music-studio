from fastapi import APIRouter

from app.api.v1 import health, playlists

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(playlists.router)
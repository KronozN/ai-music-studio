from fastapi import APIRouter

from app.api.v1 import health, playlist_items, playlists, tracks

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(playlists.router)
api_router.include_router(playlist_items.router)
api_router.include_router(tracks.router)
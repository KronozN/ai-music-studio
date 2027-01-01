from fastapi import APIRouter, Depends

from app.api.deps import require_user
from app.api.v1 import backgrounds, health, jobs, me, playlist_items, playlists, tracks

api_router = APIRouter()
protected = [Depends(require_user)]

api_router.include_router(health.router)
api_router.include_router(me.router, dependencies=protected)
api_router.include_router(playlists.router, dependencies=protected)
api_router.include_router(playlist_items.router, dependencies=protected)
api_router.include_router(backgrounds.router, dependencies=protected)
api_router.include_router(tracks.router, dependencies=protected)
api_router.include_router(jobs.router, dependencies=protected)

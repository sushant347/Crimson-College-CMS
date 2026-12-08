"""Aggregates every feature router behind the single `/api` prefix."""

from fastapi import APIRouter

from app.routers import (
    academics,
    analytics,
    audit,
    auth,
    complaints,
    cms,
    events,
    lost_found,
    notices,
    reports,
    talent,
    uploads,
    users,
)

api_router = APIRouter()

api_router.include_router(cms.router)
api_router.include_router(talent.router)
api_router.include_router(auth.router)
api_router.include_router(audit.router)
api_router.include_router(users.router)
api_router.include_router(academics.router)
api_router.include_router(complaints.router)
api_router.include_router(events.router)
api_router.include_router(lost_found.router)
api_router.include_router(notices.router)
api_router.include_router(analytics.router)
api_router.include_router(reports.router)
api_router.include_router(uploads.router)

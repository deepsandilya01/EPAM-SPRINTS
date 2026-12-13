"""Version 1 API package."""

from __future__ import annotations

from backend.app.api.v1.router import api_router, legacy_api_router, v1_router

__all__ = ["api_router", "v1_router", "legacy_api_router"]

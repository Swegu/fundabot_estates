from __future__ import annotations

import secrets
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

from app import db
from app.config import Config

_security = HTTPBasic(auto_error=False)
_DASHBOARD_PATH = Path(__file__).with_name("dashboard.html")


class SearchPayload(BaseModel):
    chat_id: str | None = None
    name: str = "Default"
    language: str | None = None
    min_price: int = Field(default=0, ge=0)
    max_price: int = Field(default=0, ge=0)
    min_sqm: int = Field(default=0, ge=0)
    max_sqm: int = Field(default=0, ge=0)
    min_rooms: int = Field(default=0, ge=0)
    max_rooms: int = Field(default=0, ge=0)
    min_bedrooms: int = Field(default=0, ge=0)
    max_bedrooms: int = Field(default=0, ge=0)
    min_year: int = Field(default=0, ge=0)
    max_year: int = Field(default=0, ge=0)
    radius_km: int = Field(default=0, ge=0)
    cities: list[str] = Field(default_factory=list)
    object_types: list[str] = Field(default_factory=list)
    energy_labels: list[str] = Field(default_factory=list)
    publication_days: int = Field(default=0, ge=0)
    delivery_mode: str = "instant"
    active: bool = False


class FlagPayload(BaseModel):
    chat_id: str
    value: bool


def create_web_app(cfg: Config, bot: Any = None) -> FastAPI:
    app = FastAPI(title="Funda Koop Bot Dashboard", version="2.0.0")

    def require_auth(credentials: Annotated[HTTPBasicCredentials | None, Depends(_security)] = None) -> None:
        if not cfg.WEB_PASSWORD:
            return
        if credentials is None or not secrets.compare_digest(credentials.password, cfg.WEB_PASSWORD):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Basic"},
            )

    @app.get("/", response_class=HTMLResponse, dependencies=[Depends(require_auth)])
    def index() -> HTMLResponse:
        return HTMLResponse(_DASHBOARD_PATH.read_text(encoding="utf-8"))

    @app.get("/api/health", dependencies=[Depends(require_auth)])
    def api_health() -> dict:
        searches = db.list_searches(cfg.DB_PATH)
        states = []
        for s in searches:
            st = db.get_search_state(cfg.DB_PATH, s["id"])
            states.append({"search_id": s["id"], "chat_id": s["chat_id"], "name": s["name"], "active": s["active"], **st})
        return {
            "status": "ok",
            "test_mode": cfg.TEST_MODE,
            "chats": len(db.list_chats(cfg.DB_PATH)),
            "searches": len(searches),
            "active_searches": sum(1 for s in searches if s["active"]),
            "listings": len(db.list_listings(cfg.DB_PATH, include_muted=True, limit=10000)),
            "watched": len(db.get_watched_listings(cfg.DB_PATH)),
            "queued_alerts": len(db.list_pending_notifications(cfg.DB_PATH)),
            "search_states": states,
        }

    @app.get("/api/chats", dependencies=[Depends(require_auth)])
    def api_chats() -> list[dict]:
        return db.list_chats(cfg.DB_PATH)

    @app.get("/api/searches", dependencies=[Depends(require_auth)])
    def api_list_searches(chat_id: str | None = None) -> list[dict]:
        searches = db.list_searches(cfg.DB_PATH, chat_id)
        for s in searches:
            s["state"] = db.get_search_state(cfg.DB_PATH, s["id"])
        return searches

    @app.post("/api/searches", status_code=201, dependencies=[Depends(require_auth)])
    def api_create_search(payload: SearchPayload) -> dict:
        chats = db.list_chats(cfg.DB_PATH)
        cid = payload.chat_id or (chats[0]["chat_id"] if chats else None)
        if not cid:
            raise HTTPException(status_code=400, detail="chat_id is required when no chats exist yet")
        data = payload.model_dump(exclude={"chat_id"})
        return db.create_search(cfg.DB_PATH, cid, data, select=False)

    @app.put("/api/searches/{search_id}", dependencies=[Depends(require_auth)])
    def api_update_search(search_id: int, payload: SearchPayload) -> dict:
        updated = db.update_search(cfg.DB_PATH, search_id, payload.model_dump(exclude={"chat_id"}))
        if not updated:
            raise HTTPException(status_code=404, detail="Search not found")
        return updated

    @app.delete("/api/searches/{search_id}", dependencies=[Depends(require_auth)])
    def api_delete_search(search_id: int) -> dict:
        if not db.delete_search(cfg.DB_PATH, search_id):
            raise HTTPException(status_code=404, detail="Search not found")
        return {"deleted": True, "id": search_id}

    @app.get("/api/listings", dependencies=[Depends(require_auth)])
    def api_listings(
        chat_id: str | None = None,
        city: str | None = None,
        min_price: int | None = None,
        max_price: int | None = None,
        watched_only: bool = False,
        include_muted: bool = False,
        q: str | None = None,
        limit: int = Query(default=200, ge=1, le=1000),
    ) -> list[dict]:
        return db.list_listings(
            cfg.DB_PATH,
            chat_id=chat_id,
            city=city,
            min_price=min_price,
            max_price=max_price,
            watched_only=watched_only,
            include_muted=include_muted,
            query=q,
            limit=limit,
        )

    @app.get("/api/listings/{listing_hash}/history", dependencies=[Depends(require_auth)])
    def api_listing_history(listing_hash: str) -> dict:
        listing = db.get_listing_by_hash(cfg.DB_PATH, listing_hash)
        if not listing:
            raise HTTPException(status_code=404, detail="Listing not found")
        return {"listing": listing, "history": db.get_price_history(cfg.DB_PATH, listing["url"])}

    @app.post("/api/listings/{listing_hash}/watch", dependencies=[Depends(require_auth)])
    def api_watch_listing(listing_hash: str, payload: FlagPayload) -> dict:
        listing = db.get_listing_by_hash(cfg.DB_PATH, listing_hash)
        if not listing:
            raise HTTPException(status_code=404, detail="Listing not found")
        return db.set_user_listing_flag(cfg.DB_PATH, payload.chat_id, listing["url"], watched=payload.value)

    @app.post("/api/listings/{listing_hash}/mute", dependencies=[Depends(require_auth)])
    def api_mute_listing(listing_hash: str, payload: FlagPayload) -> dict:
        listing = db.get_listing_by_hash(cfg.DB_PATH, listing_hash)
        if not listing:
            raise HTTPException(status_code=404, detail="Listing not found")
        return db.set_user_listing_flag(cfg.DB_PATH, payload.chat_id, listing["url"], muted=payload.value)

    return app

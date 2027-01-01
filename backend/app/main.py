"""The web app: the event API now, and the portals beside it."""
import hmac
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request

from app.config import get_settings
from app.db import connect
from app.engine.engine import Engine
from app.library import Library
from app.portal import admin, auth, bank
from app.privacy import configure_logging
from app.store import Store


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    app.state.pool = await connect(settings.database_url)
    await auth.create_first_logins(app.state.pool)
    app.state.library = Library.load()
    app.state.engine = Engine(settings, Store(app.state.pool), app.state.library)
    app.state.engine.start()
    yield
    await app.state.engine.stop()
    await app.state.pool.close()


app = FastAPI(title="Golden Hour", lifespan=lifespan)
for portal in (auth, admin, bank):
    app.include_router(portal.router)


@app.get("/health")
async def health(request: Request) -> dict:
    return {"ok": await request.app.state.pool.fetchval("SELECT true")}


@app.post("/events")
async def receive_event(request: Request, authorization: str = Header(default="")) -> dict:
    expected = f"Bearer {get_settings().city_key}"
    if not hmac.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(401, "wrong key")
    event = await request.json()
    if event["kind"] != "CONNECTION_CHECK":
        await request.app.state.engine.receive(event)
    return {"received": True}

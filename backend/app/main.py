"""The web app: the event API now, and the portals beside it."""
import hmac
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse

from app.config import get_settings
from app.db import connect
from app.engine.engine import Engine
from app.library import Library
from app.portal import admin, auth, bank
from app.privacy import configure_logging
from app.store import Store

PAGES = Path(__file__).resolve().parents[2] / "frontend" / "dist"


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


@app.get("/{path:path}", include_in_schema=False)
async def page(path: str) -> FileResponse:
    """The front end. Its own routes, such as /cases/3, all start from index.html."""
    file = (PAGES / path).resolve()
    if path.startswith("api/"):
        raise HTTPException(404, "No such address.")
    if file.is_file() and file.is_relative_to(PAGES):
        return FileResponse(file)
    return FileResponse(PAGES / "index.html", headers={"Cache-Control": "no-cache"})

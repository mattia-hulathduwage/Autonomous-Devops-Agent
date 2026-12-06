import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import admin_api
from app.api import router
from app.database import SessionLocal, init_db
from app.security.users import ensure_initial_super_user

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="ACR-Win Hub")
app.include_router(router)
app.include_router(admin_api.router)

HUB_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = HUB_DIR / "static_dist"
LEGACY_STATIC_DIR = HUB_DIR / "static"

if DIST_DIR.exists():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")
else:
    # Fallback until `npm run build` has been run inside hub/frontend.
    app.mount("/static", StaticFiles(directory=LEGACY_STATIC_DIR), name="static")


@app.on_event("startup")
def on_startup():
    init_db()
    with SessionLocal() as db:
        ensure_initial_super_user(db)


def _index() -> FileResponse:
    if DIST_DIR.exists():
        return FileResponse(DIST_DIR / "index.html")
    return FileResponse(LEGACY_STATIC_DIR / "index.html")


@app.get("/{path:path}", include_in_schema=False)
def dashboard(path: str):
    """Every non-API URL serves the dashboard; it routes /orgs/3, /logs/..., etc.
    client-side. Registered last, so real routes and static mounts win."""
    if path.startswith("api/") or path == "api":
        raise HTTPException(404, "not found")
    static_file = DIST_DIR / path
    if path and DIST_DIR.exists() and static_file.is_file() and DIST_DIR in static_file.resolve().parents:
        return FileResponse(static_file)  # favicon.svg, icons.svg
    return _index()

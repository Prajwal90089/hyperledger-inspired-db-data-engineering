import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import kernel, workspace
from .api import account, admin, datasets, imports, practice, projects, work
from .config import settings
from .db import SessionLocal

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
}


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = threading.Event()

    def sweeper():
        while True:
            try:
                with SessionLocal() as db:
                    workspace.sweep(db)
            except Exception as e:  # noqa: BLE001 - keep cleaning up after a database outage
                print(f"sweep: {type(e).__name__}: {e}")
            if stop.wait(60):
                return

    threading.Thread(target=sweeper, daemon=True).start()
    yield
    stop.set()
    for sid in list(kernel.kernels):
        kernel.stop(sid)


app = FastAPI(title="EnhanceX", version="0.1.0", lifespan=lifespan, docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")


@app.middleware("http")
async def protect(request: Request, call_next):
    # Browsers cannot add this header from another site without permission, which blocks forged requests.
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-enhancex") != "1":
        return JSONResponse({"detail": "Missing X-EnhanceX header"}, 403)
    response = await call_next(request)
    if not request.url.path.startswith("/api/docs"):
        for k, v in HEADERS.items():
            response.headers.setdefault(k, v)
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


for module in (account, admin, projects, datasets, imports, work, practice):
    app.include_router(module.router, prefix="/api/v1")


@app.get("/api/v1/health/live")
def live():
    return {"status": "ok"}


@app.get("/api/v1/health/ready")
def ready():
    try:
        with SessionLocal() as db:
            db.execute(text("select 1"))
        return {"status": "ok"}
    except Exception:  # noqa: BLE001
        return JSONResponse({"status": "database unavailable"}, 503)


dist = settings().frontend_dir
if dist.exists():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, 404)
        file = (dist / path).resolve()
        return FileResponse(file if path and file.is_relative_to(dist.resolve()) and file.is_file() else dist / "index.html")

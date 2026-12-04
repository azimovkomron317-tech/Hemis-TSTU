"""FastAPI ilova. Ishga tushirish: `uvicorn app.main:app`"""
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import get_settings
from app.db import init_db
from app.routes import anketa, auth, extra, pages, panel, telegram_hook, tickets
from app.security import LoginRequired
from app.web import render

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    if s.secret_key == "change-me":
        log.warning("SECRET_KEY o'zgartirilmagan! Ishlab chiqarishda albatta almashtiring.")
    init_db()
    if os.getenv("DISABLE_SCHEDULER") != "1":
        from app import scheduler

        scheduler.start()
        yield
        scheduler.stop()
    else:
        yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title=s.app_name, lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(SessionMiddleware, secret_key=s.secret_key, session_cookie="hp_session",
                       max_age=60 * 60 * 12, same_site="lax", https_only=s.base_url.startswith("https"))
    app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static")), name="static")
    app.include_router(auth.router)
    app.include_router(pages.router)
    app.include_router(telegram_hook.router)
    app.include_router(anketa.router)
    app.include_router(tickets.router)
    app.include_router(extra.router)
    app.include_router(panel.router)

    @app.exception_handler(LoginRequired)
    async def _login_required(request: Request, exc: LoginRequired):
        if request.method == "GET":
            request.session["next"] = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        return RedirectResponse("/login", 303)

    @app.exception_handler(HTTPException)
    async def _http_error(request: Request, exc: HTTPException):
        if request.url.path.startswith("/telegram/"):
            from fastapi.responses import JSONResponse

            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        return render(request, "error.html", code=exc.status_code, message=exc.detail, status_code=exc.status_code)

    @app.get("/healthz")
    def healthz():
        return {"ok": True, "mode": s.hemis_mode}

    return app


app = create_app()

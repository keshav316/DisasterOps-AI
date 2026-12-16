import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from sqlalchemy import create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .models import Account
from .services import google as google_service
from .routers import auth, citizen, google, live, location, rescue, sms

ROOT = Path(__file__).resolve().parents[1]
logger = logging.getLogger("uvicorn.error")


LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "[::1]")


def allowed_origins(public_url: str) -> set[str]:
    """The configured origin, plus its other loopback spellings for local HTTP use.

    Browsers treat http://localhost:8000 and http://127.0.0.1:8000 as different
    origins, and uvicorn prints the second while the default config is the first.
    """
    from urllib.parse import urlsplit

    url = urlsplit(public_url)
    if url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        return {public_url}
    port = f":{url.port}" if url.port else ""
    return {public_url} | {f"http://{host}{port}" for host in LOOPBACK_HOSTS}


def create_app(
    settings: Settings | None = None, engine: Engine | None = None
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        from .models import Base
        from sqlalchemy.orm import Session
        from .services.auth import password_hasher

        config = settings or Settings()
        db_url = config.postgres_url()
        is_sqlite = db_url.startswith("sqlite")

        engine_kwargs = {
            "hide_parameters": True,
            "connect_args": config.connect_args(),
        }
        if not is_sqlite:
            engine_kwargs.update(pool_size=10, max_overflow=10, pool_recycle=300)

        db_engine = engine or create_engine(db_url, **engine_kwargs)
        try:
            Base.metadata.create_all(db_engine)
            with Session(db_engine) as session:
                if not session.scalar(select(Account.id).limit(1)):
                    session.add_all([
                        Account(username="rescue123", role="dispatcher", password_hash=password_hasher.hash("RSC123"), phone="+919811223344"),
                        Account(username="keshav45", role="citizen", password_hash=password_hasher.hash("password123"), phone="+919876543210"),
                        Account(username="keshav99", role="citizen", password_hash=password_hasher.hash("password123"), phone="+919876543210"),
                    ])
                    session.commit()

            with db_engine.connect() as conn:
                conn.execute(select(Account.id).limit(1))
            app.state.engine = db_engine
            app.state.settings = config
            yield
        finally:
            if engine is None:
                db_engine.dispose()

    app = FastAPI(
        title="DisasterOps AI research prototype", version="0.1.0", lifespan=lifespan
    )
    app.add_middleware(GZipMiddleware, minimum_size=500)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        # FastAPI's default validation response may echo passwords, coordinates or SMS content.
        return JSONResponse({"detail": "Invalid request data"}, status_code=422)

    @app.exception_handler(SQLAlchemyError)
    async def storage_error(request: Request, exc: SQLAlchemyError):
        logger.error(
            json.dumps(
                {
                    "event": "database_error",
                    "request_id": request.state.request_id,
                    "error_type": type(exc).__name__,
                }
            )
        )
        return JSONResponse(
            {"detail": "Storage temporarily unavailable"}, status_code=503
        )

    @app.middleware("http")
    async def secure_request(request: Request, call_next):
        request.state.request_id = str(uuid4())
        api = request.url.path.startswith("/api/")
        origin = request.headers.get("origin")
        if (
            api
            and request.method not in {"GET", "HEAD", "OPTIONS"}
            and (
                (
                    origin is not None
                    and origin
                    not in allowed_origins(request.app.state.settings.server_public_url)
                )
                or request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}
            )
        ):
            response = JSONResponse(
                {"detail": "Cross-origin request denied"}, status_code=403
            )
        else:
            response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if api or request.url.path in {"/share-location", "/live", "/rescue-register"}:
            response.headers["Cache-Control"] = "no-store"
        if api:
            route = request.scope.get("route")
            logger.info(
                json.dumps(
                    {
                        "event": "api_request",
                        "request_id": request.state.request_id,
                        "method": request.method,
                        "route": getattr(route, "path", None),
                        "status": response.status_code,
                    }
                )
            )
        return response

    for router in (auth, google, citizen, rescue, sms, location, live):
        app.include_router(router.router, prefix="/api/v1")

    @app.get("/", include_in_schema=False)
    @app.get("/signin", include_in_schema=False)
    @app.get("/signup", include_in_schema=False)
    @app.get("/staff/signin", include_in_schema=False)
    def index():
        return FileResponse(
            ROOT / "index.html",
            headers={
                # Always revalidate, so a changed page is never served from an old copy.
                "Cache-Control": "no-cache",
                "Referrer-Policy": "strict-origin",
                "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline' https://unpkg.com/leaflet@1.9.4/dist/leaflet.js; "
                "style-src 'self' 'unsafe-inline' https://unpkg.com/leaflet@1.9.4/dist/leaflet.css; "
                "img-src 'self' data: https://tile.openstreetmap.org; "
                "object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
            },
        )

    @app.get("/registration", include_in_schema=False)
    @app.get("/registration.html", include_in_schema=False)
    def registration():
        return RedirectResponse("/signup")

    @app.get("/share-location", include_in_schema=False)
    def share_location():
        return FileResponse(
            ROOT / "share_location.html",
            headers={
                "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; "
                "style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'"
            },
        )

    @app.get("/navigate", include_in_schema=False)
    def navigate_page(request: Request):
        routing = request.app.state.settings.routing_origin()
        return FileResponse(
            ROOT / "navigate.html",
            headers={
                "Cache-Control": "no-cache",
                "Content-Security-Policy": "default-src 'self'; "
                "script-src 'self' https://unpkg.com/leaflet@1.9.4/dist/leaflet.js "
                "https://unpkg.com/leaflet-routing-machine@3.2.12/dist/leaflet-routing-machine.js; "
                "style-src 'self' 'unsafe-inline' https://unpkg.com/leaflet@1.9.4/dist/leaflet.css; "
                "img-src 'self' data: https://tile.openstreetmap.org; "
                f"connect-src 'self' {routing}; "
                "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
            },
        )

    @app.get("/navigate.js", include_in_schema=False)
    def navigate_script():
        return FileResponse(
            ROOT / "navigate.js",
            media_type="application/javascript",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/live", include_in_schema=False)
    def live_page():
        return FileResponse(
            ROOT / "live.html",
            headers={
                "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; "
                "style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; "
                "form-action 'none'; frame-ancestors 'none'"
            },
        )

    @app.get("/rescue-register", include_in_schema=False)
    def rescue_register_page():
        return FileResponse(
            ROOT / "rescue_register.html",
            headers={
                "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                "style-src 'self' 'unsafe-inline'; connect-src 'self'; base-uri 'none'; "
                "object-src 'none'; frame-ancestors 'none'"
            },
        )

    @app.get("/sw.js", include_in_schema=False)
    def service_worker():
        return FileResponse(
            ROOT / "sw.js",
            media_type="application/javascript",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/app.js", include_in_schema=False)
    def frontend_script():
        return FileResponse(
            ROOT / "app.js",
            media_type="application/javascript",
            headers={"Cache-Control": "no-cache"},  # revalidated each load (a 304 when unchanged)
        )

    @app.get("/styles.css", include_in_schema=False)
    def styles():
        return FileResponse(
            ROOT / "styles.css",
            media_type="text/css",
            headers={"Cache-Control": "no-cache"},  # revalidated each load (a 304 when unchanged)
        )

    @app.get("/api/v1/config")
    def config(request: Request):
        return {
            "gateway_number": request.app.state.settings.emergency_sms_gateway_number,
            "google_sign_in": google_service.configured(request.app.state.settings),
            "routing_url": request.app.state.settings.routing_url,
        }

    return app

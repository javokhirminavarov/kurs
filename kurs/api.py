from typing import Literal
from uuid import UUID

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from .auth import AuthConfig
from .admin import router as admin_router
from .notifications import router as notification_router
from .messaging import DeliveryConfig, router as messaging_router

from .branches import list_branches
from .db import require_schema, SchemaNotReady
from .snapshots import compare, coverage, snapshot_view
from .status import pilot_report, references, sources_status, source_history, source_runs, public_sources

Mode = Literal["public", "research", "synthetic"]


def create_app(dsn=None, auth_config=None, delivery_config=None, *, exposure="public"):
    if exposure not in ("public", "local"):
        raise ValueError("unknown API exposure")
    public_only = exposure == "public"
    app = FastAPI(title="KursXabar", version="0.1.0",
                  docs_url=None if public_only else "/docs",
                  redoc_url=None if public_only else "/redoc",
                  openapi_url=None if public_only else "/openapi.json")
    delivery_config = delivery_config or DeliveryConfig.from_env()
    app.include_router(notification_router(dsn, auth_config or AuthConfig.from_env(), delivery_config, public_only=public_only))
    app.include_router(admin_router(dsn, auth_config or AuthConfig.from_env(), delivery_config))
    app.include_router(messaging_router(dsn, delivery_config))

    def allowed_mode(mode: Mode = "public"):
        if public_only and mode != "public":
            raise HTTPException(422, "Only public mode is available")
        return mode

    @app.middleware('http')
    async def private_responses(request, call_next):
        response = await call_next(request)
        path = request.url.path.removeprefix(request.scope.get('root_path', ''))
        if path.startswith(('/auth/', '/notifications/', '/admin/', '/support/', '/analytics/')):
            response.headers['Cache-Control'] = 'no-store'
            response.headers['Pragma'] = 'no-cache'
        return response

    @app.exception_handler(RequestValidationError)
    def validation_error(_request, exc):
        # Never echo sensitive bodies/inputs (including raw signed Telegram data).
        return JSONResponse(status_code=422, content={'detail': 'Invalid request',
            'errors': [{'field': '.'.join(map(str, e['loc'])), 'message': e['msg']} for e in exc.errors()]})

    @app.exception_handler(ValueError)
    def invalid(_request, exc):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(LookupError)
    def missing(_request, exc):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(psycopg.Error)
    def database_error(_request, _exc):
        return JSONResponse(status_code=503, content={"detail": "database unavailable or schema not ready"})

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "kurs-core"}

    @app.get("/ready")
    def ready():
        try:
            version = require_schema(dsn)
        except SchemaNotReady:
            raise HTTPException(503, "database unavailable or schema not ready") from None
        return {"status": "ready", "migration": version}

    @app.get("/sources")
    def sources():
        return public_sources(dsn) if public_only else sources_status(dsn)

    def history(source_id: str):
        return source_history(source_id, dsn)

    def runs(source_id: str, limit: int = Query(default=100, ge=1, le=1000)):
        return source_runs(source_id, dsn, limit)

    @app.get("/currencies")
    def currencies(mode: str = Depends(allowed_mode)):
        return coverage(mode, dsn, public_only=public_only)

    @app.get("/snapshots/latest")
    def latest(mode: str = Depends(allowed_mode)):
        return snapshot_view(mode, dsn=dsn, public_only=public_only)

    @app.get("/snapshots/{snapshot_id}")
    def snapshot(snapshot_id: UUID, mode: str = Depends(allowed_mode)):
        return snapshot_view(mode, str(snapshot_id), dsn, public_only=public_only)

    @app.get("/compare")
    def comparison(currency: str = Query(min_length=3, max_length=3, pattern="^[A-Z]{3}$"),
                   amount: str = Query(max_length=50),
                   direction: Literal["Sotaman", "Sotib olaman"] = "Sotaman",
                   mode: str = Depends(allowed_mode), snapshot_id: UUID | None = None):
        return compare(currency, direction, amount, mode=mode, snapshot_id=str(snapshot_id) if snapshot_id else None, dsn=dsn, public_only=public_only)

    @app.get("/reference-rates")
    def reference_rates():
        return references(dsn)

    @app.get("/branches")
    def branches(city: str | None = None, bank: str | None = None):
        return {"data_kind": "public" if public_only else "real_research",
                "records": list_branches(dsn, city, bank, public_only=public_only)}

    def report():
        return pilot_report(dsn)

    if not public_only:
        app.get("/sources/{source_id}/history")(history)
        app.get("/sources/{source_id}/runs")(runs)
        app.get("/reports/pilot")(report)

    return app


def create_local_app(dsn=None, auth_config=None, delivery_config=None):
    """Explicit opt-in for loopback research/synthetic development only."""
    return create_app(dsn, auth_config, delivery_config, exposure="local")


app = create_app(exposure="public")

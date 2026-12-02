from typing import Literal
from uuid import UUID
from pathlib import Path

import psycopg
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from .auth import AuthConfig
from .notifications import router as notification_router
from .messaging import DeliveryConfig, router as messaging_router

from .branches import list_branches
from .db import connect
from .snapshots import compare, coverage, snapshot_view
from .status import pilot_report, references, sources_status, source_history, source_runs

Mode = Literal["public", "research", "synthetic"]


def create_app(dsn=None, auth_config=None, delivery_config=None):
    app = FastAPI(title="Kurs local core", version="0.1.0", description="Local research and synthetic comparison service. No real commercial source approved for public distribution.")
    delivery_config = delivery_config or DeliveryConfig.from_env()
    app.include_router(notification_router(dsn, auth_config or AuthConfig.from_env(), delivery_config))
    app.include_router(messaging_router(dsn, delivery_config))

    @app.middleware('http')
    async def private_responses(request, call_next):
        response = await call_next(request)
        path = request.url.path.removeprefix(request.scope.get('root_path', ''))
        if path.startswith(('/auth/', '/notifications/')):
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
        with connect(dsn) as conn:
            version = conn.execute("SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 1").fetchone()
            expected = sorted((Path(__file__).parent / "migrations").glob("*.sql"))[-1].name
            if not version or version["version"] != expected:
                raise HTTPException(503, "migrations required")
        return {"status": "ready", "migration": version["version"]}

    @app.get("/sources")
    def sources():
        return sources_status(dsn)

    @app.get("/sources/{source_id}/history")
    def history(source_id: str):
        return source_history(source_id, dsn)

    @app.get("/sources/{source_id}/runs")
    def runs(source_id: str, limit: int = Query(default=100, ge=1, le=1000)):
        return source_runs(source_id, dsn, limit)

    @app.get("/currencies")
    def currencies(mode: Mode = "public"):
        return coverage(mode, dsn)

    @app.get("/snapshots/latest")
    def latest(mode: Mode = "public"):
        return snapshot_view(mode, dsn=dsn)

    @app.get("/snapshots/{snapshot_id}")
    def snapshot(snapshot_id: UUID, mode: Mode = "public"):
        return snapshot_view(mode, str(snapshot_id), dsn)

    @app.get("/compare")
    def comparison(currency: str = Query(min_length=3, max_length=3, pattern="^[A-Z]{3}$"),
                   amount: str = Query(max_length=50),
                   direction: Literal["Sotaman", "Sotib olaman"] = "Sotaman",
                   mode: Mode = "public", snapshot_id: UUID | None = None):
        return compare(currency, direction, amount, mode=mode, snapshot_id=str(snapshot_id) if snapshot_id else None, dsn=dsn)

    @app.get("/reference-rates")
    def reference_rates():
        return references(dsn)

    @app.get("/branches")
    def branches(city: str | None = None, bank: str | None = None):
        return {"data_kind": "real_research", "records": list_branches(dsn, city, bank)}

    @app.get("/reports/pilot")
    def report():
        return pilot_report(dsn)

    return app


app = create_app()

"""Same-origin Railway entry: bundled frontend and explicitly public-only API."""
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .api import create_app


def create_hosted_app(static_dir=None, *, dsn=None, auth_config=None, delivery_config=None):
    app = FastAPI(docs_url=None,openapi_url=None,redoc_url=None)
    app.mount('/api', create_app(dsn, auth_config, delivery_config, exposure='public'))
    app.mount('/',StaticFiles(directory=static_dir or Path(__file__).resolve().parent.parent / 'frontend/dist-connected',html=True))
    return app


def main():
    import uvicorn
    uvicorn.run(create_hosted_app(),host='0.0.0.0',port=int(os.getenv('PORT','8000')),access_log=False)


if __name__ == '__main__':
    main()

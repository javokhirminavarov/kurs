import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def database_url():
    return os.getenv("KURS_DATABASE_URL", "postgresql://kurs:kurs_local@127.0.0.1:56432/kurs")

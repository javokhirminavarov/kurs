"""Explicit local research entry point; bind to loopback, never deploy this app."""
from .api import create_local_app

app = create_local_app()

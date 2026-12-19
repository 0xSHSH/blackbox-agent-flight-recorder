"""Pytest fixtures: isolated in-memory-ish SQLite and offline LLM."""
from __future__ import annotations

import os

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_blackbox.db")
os.environ.setdefault("LLM_OFFLINE_MODE", "true")
os.environ.setdefault("MCP_ENABLED", "false")

import pytest

from app.db.session import SessionLocal, init_db
from app.seed.seed_data import reset_database


@pytest.fixture(autouse=True)
def _clean_db():
    reset_database()
    yield


@pytest.fixture
def session():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()

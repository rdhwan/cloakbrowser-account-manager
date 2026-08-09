"""Regression: bm.start() RuntimeError in the rotate path must become a 409,
never escape as an unhandled exception (bare 500 in production).

Root cause: browser_manager.start() raises bare RuntimeError for transient
capacity states ("start already in progress", "no free CDP/display slots").
rotate() called it with no HTTPException conversion and the app registers no
exception handler, so concurrent scrapers on a cold account got a 500.
"""
from __future__ import annotations

import asyncio
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

import app.api.routes.rotation as rotation


def run(coro):  # type: ignore[no-untyped-def]
    return asyncio.run(coro)


def _account(account_id: uuid.UUID) -> SimpleNamespace:
    return SimpleNamespace(
        id=account_id,
        label="acct",
        status=SimpleNamespace(value="active"),
        profile=None,
        site=None,
    )


def _patch_common(monkeypatch: pytest.MonkeyPatch, account: SimpleNamespace) -> SimpleNamespace:
    site = SimpleNamespace(
        id=uuid.uuid4(),
        rotation_enabled=True,
        max_concurrency=10,
        idle_timeout_seconds=0,
    )
    user = SimpleNamespace(id=uuid.uuid4())

    monkeypatch.setattr(rotation, "get_site", lambda *a, **k: site)
    monkeypatch.setattr(rotation, "get_accounts", lambda *a, **k: ([account], 1))

    # bm whose start() raises the exact transient RuntimeError from production
    bm = MagicMock()
    bm.get_status.return_value = "stopped"
    bm.get_state.return_value = None

    async def _raise_start(*a, **k):  # type: ignore[no-untyped-def]
        raise RuntimeError("Browser start already in progress for this account")

    bm.start = _raise_start

    request = MagicMock()
    request.app.state.browser_manager = bm
    monkeypatch.setattr(rotation, "_bm", lambda req: bm)
    return user


def test_rotate_start_runtimeerror_becomes_409(monkeypatch: pytest.MonkeyPatch) -> None:
    account_id = uuid.uuid4()
    account = _account(account_id)
    user = _patch_common(monkeypatch, account)

    with pytest.raises(HTTPException) as exc_info:
        run(rotation._rotate_once(MagicMock(), MagicMock(), SimpleNamespace(
            id=uuid.uuid4(), rotation_enabled=True, max_concurrency=10,
            idle_timeout_seconds=0,
        ), user))

    assert exc_info.value.status_code == 409
    assert "Browser unavailable" in exc_info.value.detail


def test_blocking_rotate_retries_start_contention_then_409(monkeypatch: pytest.MonkeyPatch) -> None:
    """With wait_seconds>0, start-contention is retried until the deadline,
    then surfaces as a 409 timeout — never an escaping RuntimeError."""
    account_id = uuid.uuid4()
    account = _account(account_id)
    site = SimpleNamespace(
        id=uuid.uuid4(), rotation_enabled=True, max_concurrency=10,
        idle_timeout_seconds=0,
    )
    user = _patch_common(monkeypatch, account)
    monkeypatch.setattr(rotation, "get_site", lambda *a, **k: site)

    # speed up the loop: no real sleeping
    async def _no_sleep(*a, **k):  # type: ignore[no-untyped-def]
        return None
    monkeypatch.setattr(rotation.asyncio, "sleep", _no_sleep)

    with pytest.raises(HTTPException) as exc_info:
        run(rotation.rotate(site.id, MagicMock(), MagicMock(), user, wait_seconds=1))

    assert exc_info.value.status_code == 409
    assert "No account became available" in exc_info.value.detail

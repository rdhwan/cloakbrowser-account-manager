from __future__ import annotations

from collections.abc import Generator
from unittest.mock import MagicMock

import pytest


# ponytail: shadows the session-scoped autouse db fixture in tests/conftest.py
# so unit tests never touch Postgres
@pytest.fixture(scope="session", autouse=True)
def db() -> Generator[MagicMock, None, None]:
    yield MagicMock()

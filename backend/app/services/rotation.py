"""Round-robin account rotation service."""
from __future__ import annotations

import uuid
from collections import defaultdict
from threading import Lock

# ponytail: global lock per site, per-site locks if throughput matters
_locks: dict[uuid.UUID, Lock] = defaultdict(Lock)
_counters: dict[uuid.UUID, int] = defaultdict(int)


def get_next_account_id(site_id: uuid.UUID, account_ids: list[uuid.UUID]) -> uuid.UUID | None:
    """Return next account ID in round-robin order. Thread-safe per site."""
    if not account_ids:
        return None
    with _locks[site_id]:
        idx = _counters[site_id] % len(account_ids)
        _counters[site_id] += 1
    return account_ids[idx]


def reset_counter(site_id: uuid.UUID) -> None:
    """Reset round-robin counter for a site (e.g. after account list changes)."""
    with _locks[site_id]:
        _counters[site_id] = 0

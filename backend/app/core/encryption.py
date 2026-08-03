"""Fernet encryption for proxy passwords."""
from __future__ import annotations

from urllib.parse import urlparse

from cryptography.fernet import Fernet

from app.core.config import settings

_fernet: Fernet | None = None


def get_fernet() -> Fernet:
    global _fernet
    if _fernet is None:
        if not settings.ENCRYPTION_KEY:
            raise RuntimeError("ENCRYPTION_KEY must be set in .env")
        _fernet = Fernet(settings.ENCRYPTION_KEY.encode())
    return _fernet


def encrypt(value: str) -> str:
    return get_fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return get_fernet().decrypt(value.encode()).decode()


def mask_proxy(proxy: str) -> str:
    """Return scheme://host:port — strip credentials."""
    if not proxy:
        return proxy
    # handle host:port:user:pass format
    parts = proxy.split(":")
    if len(parts) == 4 and not proxy.startswith(("http://", "https://", "socks5://")):
        host, port = parts[0], parts[1]
        return f"http://{host}:{port}"
    parsed = urlparse(proxy)
    if parsed.hostname and parsed.port:
        return f"{parsed.scheme}://{parsed.hostname}:{parsed.port}"
    return proxy

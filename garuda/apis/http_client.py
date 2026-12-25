"""Shared HTTP session with connection pooling, retries, and a lightweight TTL cache."""

import threading
import time
from typing import Any, Dict, Optional, Tuple
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

_SESSION_LOCAL = threading.local()
_CACHE_LOCK = threading.Lock()
_TTL_CACHE: Dict[str, Tuple[float, Any]] = {}
DEFAULT_CACHE_TTL = 300.0  # 5 minutes


def get_session() -> requests.Session:
    """Return a thread-local requests.Session with connection pooling and retries."""
    session = getattr(_SESSION_LOCAL, "session", None)
    if session is None:
        session = requests.Session()
        retry = Retry(
            total=2,
            backoff_factor=0.3,
            status_forcelist=(502, 503, 504),
            allowed_methods=frozenset(["GET", "POST"]),
        )
        adapter = HTTPAdapter(pool_connections=16, pool_maxsize=16, max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        _SESSION_LOCAL.session = session
    return session


def get_cached(key: str) -> Optional[Any]:
    """Retrieve a cached value if present and unexpired."""
    now = time.monotonic()
    with _CACHE_LOCK:
        entry = _TTL_CACHE.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if now >= expires_at:
            _TTL_CACHE.pop(key, None)
            return None
        return value


def set_cached(key: str, value: Any, ttl: float = DEFAULT_CACHE_TTL) -> None:
    """Store a value in the TTL cache."""
    with _CACHE_LOCK:
        _TTL_CACHE[key] = (time.monotonic() + ttl, value)


def clear_cache() -> None:
    """Clear all cached entries."""
    with _CACHE_LOCK:
        _TTL_CACHE.clear()

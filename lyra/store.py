"""Tiny JSON-file persistence plus a TTL cache, so the HUD doesn't hammer APIs."""
import json
import threading
import time
from functools import wraps

from .config import DATA_DIR

_lock = threading.Lock()


def load(name: str, default):
    path = DATA_DIR / f"{name}.json"
    with _lock:
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return default


def save(name: str, value) -> None:
    path = DATA_DIR / f"{name}.json"
    with _lock:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)


def cached(seconds: int):
    """Cache a function's result per-arguments for `seconds`."""

    def deco(fn):
        cache: dict = {}

        @wraps(fn)
        def wrapper(*args, **kwargs):
            key = (args, tuple(sorted(kwargs.items())))
            hit = cache.get(key)
            if hit and time.time() - hit[0] < seconds:
                return hit[1]
            value = fn(*args, **kwargs)
            cache[key] = (time.time(), value)
            return value

        wrapper.cache_clear = cache.clear
        return wrapper

    return deco

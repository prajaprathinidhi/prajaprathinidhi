"""A small in-memory rate limiter. Counts are per process and reset on restart."""
import time
from collections import deque

_hits = {}


def _recent(key, seconds):
    hits = _hits.get(key, deque())
    while hits and hits[0] < time.monotonic() - seconds:
        hits.popleft()
    if not hits:
        _hits.pop(key, None)
    return hits


def is_limited(key, limit, seconds):
    return len(_recent(key, seconds)) >= limit


def record(key):
    _hits.setdefault(key, deque()).append(time.monotonic())


def reset(key=None):
    if key is None:
        _hits.clear()
    else:
        _hits.pop(key, None)

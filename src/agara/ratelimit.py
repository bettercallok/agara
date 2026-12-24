"""A small in-memory limit for sign-in and the public link page.

It counts per API process, which is right for the single `api` container in compose.yaml.
"""

import time
from collections import defaultdict, deque

from fastapi import HTTPException

_hits: dict[str, deque[float]] = defaultdict(deque)


def limit(key: str, times: int, seconds: int) -> None:
    cutoff = time.monotonic() - seconds
    if len(_hits) > 10_000:
        for k in [k for k, v in _hits.items() if not v or v[-1] < cutoff]:
            del _hits[k]
    hits = _hits[key]
    while hits and hits[0] < cutoff:
        hits.popleft()
    if len(hits) >= times:
        raise HTTPException(429, "Too many tries. Please wait a little and try again.")
    hits.append(time.monotonic())

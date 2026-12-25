"""Slows down anyone guessing links. Only wrong guesses count, so families sharing one
mobile network address are never blocked for opening real links."""

import time
from collections import OrderedDict, deque
from collections.abc import Callable

from app.voice.errors import TooMany


class WrongGuesses:
    def __init__(
        self,
        limit: int = 30,
        window: float = 600,
        max_callers: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._limit, self._window, self._max_callers = limit, window, max_callers
        self._clock = clock
        self._guesses: OrderedDict[str, deque[float]] = OrderedDict()

    def check(self, caller: str) -> None:
        guesses = self._guesses.get(caller)
        if guesses is None:
            return
        while guesses and guesses[0] <= self._clock() - self._window:
            guesses.popleft()
        if not guesses:
            del self._guesses[caller]
        elif len(guesses) >= self._limit:
            raise TooMany("Too many tries. Please wait a few minutes.")

    def add(self, caller: str) -> None:
        self._guesses.setdefault(caller, deque()).append(self._clock())
        self._guesses.move_to_end(caller)
        if len(self._guesses) > self._max_callers:
            self._guesses.popitem(last=False)

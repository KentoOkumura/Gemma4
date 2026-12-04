"""Bound read-only SDK operations, including SDK calls without socket timeouts."""

from __future__ import annotations

import math
import signal
import threading


class _ReadExpired(BaseException):
    """Do not let requests' OSError/Exception retry handlers swallow the deadline."""


def read_with_deadline(operation, seconds):
    """POSIX main-thread total deadline; never use this to retry a mutation."""
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("API read deadline must be finite and positive")
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("API read deadline requires the main thread")
    if any(signal.getitimer(signal.ITIMER_REAL)):
        raise RuntimeError("API read deadline cannot replace an existing timer")
    previous = signal.getsignal(signal.SIGALRM)

    def expired(signum, frame):
        raise _ReadExpired()

    signal.signal(signal.SIGALRM, expired)
    try:
        signal.setitimer(signal.ITIMER_REAL, seconds)
        try:
            return operation()
        except _ReadExpired:
            raise TimeoutError("Kaggle read exceeded its total deadline") from None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)

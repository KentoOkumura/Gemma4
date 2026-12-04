"""Reserve finalization time; interrupted tasks are never sealed as failures."""

import signal
import time


class CorpusDeadline(BaseException):
    """Bypass per-task Exception handlers and save only complete task results."""


class CorpusTimeBudget:
    def __init__(self, deadline):
        self.deadline = deadline

    def __enter__(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise CorpusDeadline()
        self.previous = signal.getsignal(signal.SIGALRM)
        signal.signal(signal.SIGALRM, self.expired)
        signal.setitimer(signal.ITIMER_REAL, remaining)
        return self

    def expired(self, *_):
        raise CorpusDeadline()

    def __exit__(self, *_):
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, self.previous)

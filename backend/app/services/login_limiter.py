from datetime import datetime, timedelta
from math import ceil
from threading import Lock

MAX_FAILURES = 5
WINDOW = timedelta(minutes=1)


class LoginLimiter:
    """Counts recent failed logins per email, in memory, so for one instance only."""

    def __init__(self) -> None:
        self._failures: dict[str, list[datetime]] = {}
        self._lock = Lock()  # requests run in several threads

    def start_attempt(self, email: str, now: datetime) -> int:
        """Return 0 if the attempt may go ahead, or the seconds left to wait.

        An attempt counts as failed until `reset` is called. Counting it only after
        the slow password check would let many parallel guesses through.
        """
        with self._lock:
            self._forget_old_failures(now)
            failures = self._failures.setdefault(email, [])
            if len(failures) >= MAX_FAILURES:
                return ceil((failures[0] + WINDOW - now).total_seconds())
            failures.append(now)
            return 0

    def reset(self, email: str) -> None:
        with self._lock:
            self._failures.pop(email, None)

    def _forget_old_failures(self, now: datetime) -> None:
        """For every email, or the dictionary would grow for ever."""
        self._failures = {
            email: recent
            for email, times in self._failures.items()
            if (recent := [time for time in times if time > now - WINDOW])
        }

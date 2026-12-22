"""Sign-in codes and rate limits."""

from collections import deque
import secrets
from threading import Lock
import time

from returnlab.config import (
    SIGNIN_CODE_BYTES,
    SIGNIN_CODE_TTL_SECONDS,
    SIGNIN_MAX_FAILURES,
    SIGNIN_WINDOW_SECONDS,
)
from returnlab.exceptions import Reject


class Authenticator:
    """Share the sign-in limit across users."""

    def __init__(self, actors, clock=time.monotonic):
        self.clock = clock
        self.codes = {secrets.token_urlsafe(SIGNIN_CODE_BYTES): actor for actor in actors}
        self.codes_expire = clock() + SIGNIN_CODE_TTL_SECONDS
        self.failures = deque(maxlen=SIGNIN_MAX_FAILURES)
        self.signin_lock = Lock()

    def redeem_code(self, code: str) -> str:
        """Verify and consume a one-use code."""
        with self.signin_lock:
            now = self.clock()
            while self.failures and now - self.failures[0] >= SIGNIN_WINDOW_SECONDS:
                self.failures.popleft()
            if len(self.failures) == SIGNIN_MAX_FAILURES:
                raise Reject(429)
            matched_key = None
            if now < self.codes_expire and code.isascii():
                for candidate, _mapped_actor in list(self.codes.items()):
                    if secrets.compare_digest(code, candidate):
                        matched_key = candidate
            actor = self.codes.pop(matched_key, None) if matched_key is not None else None
            if actor is None:
                self.failures.append(now)
                raise Reject(403)
            return actor

"""Sessions and cookies."""

from dataclasses import dataclass
from http.cookies import CookieError, SimpleCookie
import secrets
from threading import Lock
import time

from returnlab.config import (
    CSRF_TOKEN_BYTES,
    SESSION_COOKIE_NAME,
    SESSION_KEY_BYTES,
    SESSION_TTL_SECONDS,
)


@dataclass(frozen=True)
class Session:
    actor: str
    role: str
    token: str
    expires: float


def get_session(env: dict, sessions: dict[str, Session], now: float):
    """Read an active session from the cookie."""
    jar = SimpleCookie()
    try:
        jar.load(env.get("HTTP_COOKIE", ""))
    except CookieError:
        return None, None
    key = jar[SESSION_COOKIE_NAME].value if SESSION_COOKIE_NAME in jar else ""
    session = sessions.get(key)
    if session and session.expires > now:
        return key, session
    return None, None


def format_session_cookie(key: str) -> str:
    """Build the HttpOnly session cookie."""
    return (
        f"{SESSION_COOKIE_NAME}={key}; HttpOnly; SameSite=Strict; "
        f"Path=/; Max-Age={SESSION_TTL_SECONDS}"
    )


def format_expired_cookie() -> str:
    """Expire the cookie on logout."""
    return f"{SESSION_COOKIE_NAME}=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/"


class SessionManager:
    """Store sessions in memory under a lock."""

    def __init__(self, roles: dict[str, str], clock=time.monotonic):
        self.roles = roles
        self.clock = clock
        self.sessions: dict[str, Session] = {}
        self.session_lock = Lock()

    def prune_sessions(self, now: float) -> None:
        """Remove expired sessions while holding session_lock."""
        expired = [k for k, sess in self.sessions.items() if sess.expires <= now]
        for k in expired:
            self.sessions.pop(k, None)

    def issue(self, actor: str) -> tuple[str, Session]:
        """Create separate session and CSRF secrets."""
        if actor not in self.roles:
            raise ValueError("unknown actor")
        now = self.clock()
        key = secrets.token_urlsafe(SESSION_KEY_BYTES)
        created = Session(
            actor,
            self.roles[actor],
            secrets.token_urlsafe(CSRF_TOKEN_BYTES),
            now + SESSION_TTL_SECONDS,
        )
        with self.session_lock:
            self.prune_sessions(now)
            self.sessions[key] = created
        return key, created

    def resolve(self, env: dict) -> tuple[str | None, Session | None]:
        """Remove expired sessions and find the current one."""
        now = self.clock()
        with self.session_lock:
            self.prune_sessions(now)
            return get_session(env, self.sessions, now)

    def revoke(self, key: str | None) -> None:
        """End the session on logout."""
        if key is not None:
            with self.session_lock:
                self.sessions.pop(key, None)

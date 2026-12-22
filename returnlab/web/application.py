"""ReturnLab WSGI entry point."""

import sqlite3
import time

from returnlab.config import DEFAULT_ORIGIN
from returnlab.exceptions import Reject
from returnlab.security.authentication import Authenticator
from returnlab.security.authorization import validate_role_map
from returnlab.security.headers import append_retry_after, default_security_headers
from returnlab.security.session import Session, SessionManager
from returnlab.web.response import finalize_response
from returnlab.web.routes import dispatch_request


class Portal:
    """Handle sessions, requests and errors."""

    def __init__(
        self,
        database,
        origin: str = DEFAULT_ORIGIN,
        roles: dict[str, str] | None = None,
        clock=time.monotonic,
    ):
        self.database = database
        self.origin = origin
        self.clock = clock
        validated_roles = validate_role_map(roles)
        self._session_manager = SessionManager(validated_roles, clock=clock)
        self._authenticator = Authenticator(validated_roles, clock=clock)

        self.roles = self._session_manager.roles
        self.sessions = self._session_manager.sessions
        self.session_lock = self._session_manager.session_lock
        self.codes = self._authenticator.codes
        self.codes_expire = self._authenticator.codes_expire
        self.failures = self._authenticator.failures
        self.signin_lock = self._authenticator.signin_lock

    def redeem(self, code: str) -> tuple[str, Session]:
        """Exchange a code for a session."""
        actor = self._authenticator.redeem_code(code)
        return self.issue(actor)

    def issue(self, actor: str) -> tuple[str, Session]:
        """Start a session for a known user."""
        return self._session_manager.issue(actor)

    def resolve_session(self, env: dict) -> tuple[str | None, Session | None]:
        """Find the active session for this request."""
        return self._session_manager.resolve(env)

    def revoke_session(self, key: str | None) -> None:
        """Revoke a session."""
        self._session_manager.revoke(key)

    def dispatch(self, env: dict, headers: list[tuple[str, str]]) -> tuple[int, str]:
        """Return the HTTP status and page content."""
        return dispatch_request(self, env, headers)

    def __call__(self, env: dict, start_response) -> list[bytes]:
        headers = default_security_headers()
        try:
            status, text = self.dispatch(env, headers)
        except Reject as err:
            status, text = err.code, ""
            if status == 429:
                append_retry_after(headers)
        except sqlite3.Error:
            status, text = 503, ""
        return finalize_response(status, text, headers, start_response)

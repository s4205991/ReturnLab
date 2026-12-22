"""Audit logging."""

import time

from returnlab.persistence import audit_repository
from returnlab.persistence.database import connection


def audit(db, actor: str, action: str, status: int, oid: int | None = None) -> None:
    """Log outcomes without tokens or return text."""
    audit_repository.insert_audit(db, int(time.time()), actor, action, status, oid)


def record_csrf_denial(database_path, actor: str) -> None:
    """Log CSRF failures in a separate transaction."""
    with connection(database_path, write=True) as db:
        audit(db, actor, "csrf", 403)

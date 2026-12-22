"""Credit approvals."""

from returnlab.config import ACTIONS
from returnlab.persistence import credit_repository, order_repository
from returnlab.persistence.database import connection
from returnlab.security.authorization import can_approve_credit
from returnlab.services import audit_service


def approve(db, role: str, oid: int) -> int:
    """Issue one credit inside a write transaction."""
    if not can_approve_credit(role):
        return 403
    if order_repository.transition_pending_to_credited(db, oid) != 1:
        return 409 if order_repository.is_credited(db, oid) else 404
    credit_repository.insert_from_order_price(db, oid)
    return 201


def approve_credit(database_path, actor: str, role: str, oid: int) -> int:
    """Commit the credit and audit together."""
    with connection(database_path, write=True) as db:
        status = approve(db, role, oid)
        audit_service.audit(db, actor, ACTIONS["/approve"], status, oid)
    return status

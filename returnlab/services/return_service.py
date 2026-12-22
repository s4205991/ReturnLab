"""Customer returns."""

from returnlab.config import ACTIONS
from returnlab.persistence import order_repository
from returnlab.persistence.database import connection
from returnlab.security.authorization import can_request_return
from returnlab.services import audit_service, order_service


def request_return(db, actor: str, role: str, oid: int, reason: str) -> int:
    """Use 404 for hidden orders and 409 for visible conflicts."""
    if not can_request_return(role):
        return 403
    if order_repository.transition_paid_to_pending(db, oid, actor, reason) == 1:
        return 201
    return 409 if order_service.detail(db, actor, role, oid) else 404


def submit_return_request(database_path, actor: str, role: str, oid: int, reason: str) -> int:
    """Save the return and audit together."""
    with connection(database_path, write=True) as db:
        status = request_return(db, actor, role, oid, reason)
        audit_service.audit(db, actor, ACTIONS["/request"], status, oid)
    return status

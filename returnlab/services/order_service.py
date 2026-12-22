"""Order access rules."""

from returnlab.persistence import order_repository
from returnlab.persistence.database import connection
from returnlab.security.authorization import is_customer, is_reviewer


def search(db, actor: str, term: str):
    """Search the user's own orders."""
    return order_repository.search_by_owner(db, actor, term)


def detail(db, actor: str, role: str, oid: int):
    """Apply role and ownership checks."""
    if is_reviewer(role):
        return order_repository.find_for_reviewer(db, oid)
    return order_repository.find_for_customer(db, oid, actor)


def search_orders(database_path, actor: str, term: str):
    """Find purchases by product name."""
    with connection(database_path) as db:
        return search(db, actor, term)


def home_orders(database_path, actor: str, role: str):
    """Show personal orders or the review queue."""
    with connection(database_path) as db:
        if is_customer(role):
            return order_repository.list_customer_orders(db, actor)
        if is_reviewer(role):
            return order_repository.list_pending_returns(db)
        return []


def get_order_detail(database_path, actor: str, role: str, oid: int):
    """Return a visible order or None."""
    with connection(database_path) as db:
        return detail(db, actor, role, oid)

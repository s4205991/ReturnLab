"""Audit queries."""


def insert_audit(db, at_s: int, actor: str, action: str, status: int, oid: int | None = None) -> None:
    """Log an event in the current transaction."""
    db.execute(
        "INSERT INTO audit(at_s,actor,action,result,order_id) VALUES(?,?,?,?,?)",
        (at_s, actor, action, status, oid),
    )


def list_successful_approvals(db):
    """List approved orders and reviewers."""
    return db.execute(
        "SELECT order_id, actor FROM audit WHERE action='approve' AND result=201 "
        "ORDER BY order_id, actor"
    ).fetchall()

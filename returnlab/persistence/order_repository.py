"""Order queries. The caller controls commits."""


def search_by_owner(db, owner: str, term: str):
    """Find literal matches in the owner's orders."""
    return db.execute(
        "SELECT id,product FROM orders WHERE owner=? AND instr(product,?)>0 ORDER BY id",
        (owner, term),
    ).fetchall()


def find_for_customer(db, oid: int, owner: str):
    """Fetch the customer's own order."""
    return db.execute(
        "SELECT id,product,paid,state,reason FROM orders WHERE id=? AND owner=?",
        (oid, owner),
    ).fetchone()


def find_for_reviewer(db, oid: int):
    """Fetch a pending or credited order."""
    return db.execute(
        "SELECT id,product,paid,state,reason FROM orders "
        "WHERE id=? AND state IN ('pending','credited')",
        (oid,),
    ).fetchone()


def list_customer_orders(db, owner: str):
    """List the customer's purchases."""
    return db.execute(
        "SELECT id, product, paid, state FROM orders WHERE owner=? ORDER BY id",
        (owner,),
    ).fetchall()


def list_pending_returns(db):
    """List orders awaiting review."""
    return db.execute(
        "SELECT id, product, paid, owner FROM orders WHERE state='pending' ORDER BY id"
    ).fetchall()


def transition_paid_to_pending(db, oid: int, owner: str, reason: str) -> int:
    """Request a return for the owner's paid order."""
    cursor = db.execute(
        "UPDATE orders SET state='pending',reason=? "
        "WHERE id=? AND owner=? AND state='paid'",
        (reason, oid, owner),
    )
    return cursor.rowcount


def transition_pending_to_credited(db, oid: int) -> int:
    """Claim a pending order once."""
    cursor = db.execute(
        "UPDATE orders SET state='credited' WHERE id=? AND state='pending'",
        (oid,),
    )
    return cursor.rowcount


def is_credited(db, oid: int) -> bool:
    """Check whether the order was credited."""
    row = db.execute(
        "SELECT 1 FROM orders WHERE id=? AND state='credited'",
        (oid,),
    ).fetchone()
    return row is not None


def list_credited_prices(db):
    """List original prices for credited orders."""
    return db.execute(
        "SELECT id, paid FROM orders WHERE state='credited' ORDER BY id"
    ).fetchall()

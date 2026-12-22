"""Credit queries."""


def insert_from_order_price(db, oid: int) -> None:
    """Use the original purchase price."""
    db.execute(
        "INSERT INTO credits(order_id,amount) SELECT id,paid FROM orders WHERE id=?",
        (oid,),
    )


def find_credit_amount(db, oid: int):
    """Look up the credit amount."""
    return db.execute(
        "SELECT amount FROM credits WHERE order_id=?",
        (oid,),
    ).fetchone()


def find_verified_credit_amount(db, oid: int):
    """Check the credit against the paid amount."""
    return db.execute(
        "SELECT c.amount FROM credits c JOIN orders o ON o.id=c.order_id "
        "WHERE o.id=? AND o.state='credited' AND c.amount=o.paid",
        (oid,),
    ).fetchone()


def list_all_credits(db):
    """List credits by order ID."""
    return db.execute(
        "SELECT order_id, amount FROM credits ORDER BY order_id"
    ).fetchall()

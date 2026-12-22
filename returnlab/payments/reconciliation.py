"""Verify payments without issuing new ones."""

from pathlib import Path

from returnlab.exceptions import ReviewRequired
from returnlab.payments.provider import lookup_payment_readonly
from returnlab.persistence import audit_repository, credit_repository, order_repository
from returnlab.persistence.database import connection


def check_ledger(db, expected: dict) -> None:
    """Check orders, credits and audits against the expected batch."""
    states = order_repository.list_credited_prices(db)
    credits = credit_repository.list_all_credits(db)
    approvals = audit_repository.list_successful_approvals(db)
    prices = sorted((oid, paid) for oid, (paid, _) in expected.items())
    actors = sorted((oid, actor) for oid, (_, actor) in expected.items())
    for label, rows, target in (
        ("orders", states, prices),
        ("credits", credits, prices),
        ("audit", approvals, actors),
    ):
        if [tuple(row) for row in rows] != target:
            raise ReviewRequired(f"Batch mismatch in {label}")


def recover(folder, oid: int) -> str:
    """Match an existing receipt or stop for review."""
    folder = Path(folder)
    row = lookup_payment_readonly(folder / "provider.db", f"return-{oid}")
    if row is None:
        raise ReviewRequired("Provider outcome unavailable")
    amount, receipt = row
    if not receipt.strip():
        raise ReviewRequired("Empty receipt")
    with connection(folder / "merchant.db", write=True) as db:
        credit = credit_repository.find_verified_credit_amount(db, oid)
        if credit is None or credit[0] != amount:
            raise ReviewRequired("Unmatched credit")
        saved = db.execute(
            "SELECT order_id, amount, receipt FROM confirmation WHERE order_id=? OR receipt=?",
            (oid, receipt),
        ).fetchall()
        if saved:
            if [tuple(r) for r in saved] != [(oid, amount, receipt)]:
                raise ReviewRequired("Conflicting confirmation")
            return "already confirmed"
        db.execute("INSERT INTO confirmation VALUES(?,?,?)", (oid, amount, receipt))
    return "confirmed"

"""Simulate a payment provider."""

from contextlib import closing
from pathlib import Path
import sqlite3

from returnlab.persistence.database import connection

REMOTE_SCHEMA = """CREATE TABLE payment(
    request_key TEXT PRIMARY KEY CHECK(length(request_key)>0),
    amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount>0),
    receipt TEXT NOT NULL UNIQUE)"""


def initialise_provider(provider_path: Path) -> None:
    """Create the payment ledger."""
    with connection(provider_path, write=True) as db:
        db.execute(REMOTE_SCHEMA)


def settle_provider(provider_path: Path, key: str, amount: int) -> tuple[str, str]:
    """Accept each payment key once."""
    if not isinstance(key, str) or not key.strip():
        raise ValueError("request_key must be a non-empty string")
    if type(amount) is not int or amount <= 0:
        raise ValueError("amount must be a positive integer")
    with connection(provider_path, write=True) as db:
        row = db.execute(
            "SELECT amount,receipt FROM payment WHERE request_key=?",
            (key,),
        ).fetchone()
        if row:
            if row["amount"] != amount:
                raise ValueError("payment parameters changed")
            return row["receipt"], "reconciled"
        receipt = "receipt-" + key
        db.execute("INSERT INTO payment VALUES(?,?,?)", (key, amount, receipt))
        return receipt, "accepted"


def accept(provider_path: Path, key: str, amount: int) -> str:
    """Reject retries with a different amount."""
    return settle_provider(provider_path, key, amount)[0]


def lookup_payment_readonly(provider_path: Path, key: str):
    """Read a payment without changing it."""
    uri = Path(provider_path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as provider_db:
        return provider_db.execute(
            "SELECT amount, receipt FROM payment WHERE request_key=?",
            (key,),
        ).fetchone()

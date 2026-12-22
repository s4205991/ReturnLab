"""SQLite transactions."""

from contextlib import contextmanager
import sqlite3

from returnlab.config import DB_TIMEOUT_SECONDS


@contextmanager
def connection(path, write: bool = False):
    """Roll back failed writes and close the connection."""
    db = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        if write:
            db.execute("BEGIN IMMEDIATE")
        yield db
        if write:
            db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.rollback()
        raise
    finally:
        db.close()

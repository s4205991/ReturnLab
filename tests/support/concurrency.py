"""Concurrent approval tests."""

from concurrent.futures import ThreadPoolExecutor
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier

from returnlab.persistence.database import connection
from tests.support.harness import Lab

ARMS = ("split", "recheck", "unique", "guarded")


def run_arm(arm: str, workers: int) -> dict:
    """Run one trial on a fresh database."""
    if arm not in ARMS or not 2 <= workers <= 12:
        raise ValueError("unknown arm or invalid worker count")
    with TemporaryDirectory(prefix="rl-race-") as temp:
        l = Lab(temp)
        gate = Barrier(workers, timeout=20)
        if arm != "guarded":
            with connection(l.path) as db:
                db.execute("CREATE TABLE comparison(order_id INTEGER, amount INTEGER)")
                if arm == "unique":
                    db.execute("CREATE UNIQUE INDEX single_credit ON comparison(order_id)")

        def attempt(_):
            # All workers read before writing.
            with connection(l.path) as db:
                row = db.execute("SELECT state,paid FROM orders WHERE id=103").fetchone()
            if row["state"] != "pending":
                raise RuntimeError("the barrier precondition did not hold")
            gate.wait()
            if arm == "guarded":
                # Recheck the order at approval time.
                status = l.send("reviewer", "/approve", {"id": 103}, post=True).status
                return {201: "created", 409: "state_reject"}[status]
            try:
                with connection(l.path, write=True) as db:
                    if arm == "recheck":
                        changed = db.execute(
                            "UPDATE orders SET state='credited' "
                            "WHERE id=103 AND state='pending'"
                        )
                        if changed.rowcount != 1:
                            return "state_reject"
                    else:
                        db.execute("UPDATE orders SET state='credited' WHERE id=103")
                    db.execute("INSERT INTO comparison VALUES(103,?)", (row["paid"],))
            except sqlite3.IntegrityError as exc:
                if arm == "unique" and exc.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE":
                    return "unique_reject"
                raise
            return "created"

        with ThreadPoolExecutor(max_workers=workers) as pool:
            responses = list(pool.map(attempt, range(workers)))
        sql = (
            "SELECT count(*),coalesce(sum(amount),0) FROM credits WHERE order_id=103"
            if arm == "guarded"
            else "SELECT count(*),coalesce(sum(amount),0) FROM comparison WHERE order_id=103"
        )
        count, value = l.sql(sql)[0]
        state = l.sql("SELECT state FROM orders WHERE id=103")[0][0]
        logs = l.sql(
            "SELECT count(*) FROM audit WHERE order_id=103 AND action='approve' AND result=201"
        )[0][0]
        if count != responses.count("created") or value != count * 95000 or state != "credited":
            raise RuntimeError("recorded decisions do not reconcile with committed data")
        if arm == "guarded" and logs != count:
            raise RuntimeError("success audit does not reconcile")
        return {
            "arm": arm,
            "created": responses.count("created"),
            "state_reject": responses.count("state_reject"),
            "unique_reject": responses.count("unique_reject"),
            "entries": count,
            "total_vnd": value,
            "end_state": state,
            "success_events": logs if arm == "guarded" else None,
        }

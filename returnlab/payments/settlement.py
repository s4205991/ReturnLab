"""Simulate settlement with two local databases."""

import argparse
import json
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from returnlab.payments.provider import REMOTE_SCHEMA as REMOTE
from returnlab.payments.provider import accept, initialise_provider, settle_provider
from returnlab.persistence import credit_repository
from returnlab.persistence.database import connection
from returnlab.persistence.seed import CORE_ORDERS, initialise as initialise_merchant
from returnlab.services import audit_service, credit_service

REPO_ROOT = Path(__file__).resolve().parents[2]

SCHEMA = """CREATE TABLE confirmation(
    order_id INTEGER PRIMARY KEY,
    amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount>0),
    receipt TEXT NOT NULL UNIQUE,
    FOREIGN KEY(order_id) REFERENCES credits(order_id),
    FOREIGN KEY(order_id,amount) REFERENCES orders(id,paid))"""

COUNT_QUERIES = {
    "confirmation": "SELECT count(*),COALESCE(sum(amount),0) FROM confirmation",
    "payment": "SELECT count(*),COALESCE(sum(amount),0) FROM payment",
}


def initialise(folder: Path) -> None:
    """Set up both databases and approve order 103."""
    folder = Path(folder)
    merchant, provider_path = folder / "merchant.db", folder / "provider.db"
    initialise_merchant(merchant, orders=CORE_ORDERS)
    with connection(merchant, write=True) as db:
        db.execute(SCHEMA)
        if credit_service.approve(db, "reviewer", 103) != 201:
            raise RuntimeError("fixture requires an eligible credit")
        audit_service.audit(db, "reviewer", "approve", 201, 103)
    initialise_provider(provider_path)


def deliver(folder: Path, oid: int, stop_after_accept: bool = False) -> str:
    """Send a credit and save its receipt. Lost keys risk duplicates."""
    folder = Path(folder)
    merchant, provider_path = folder / "merchant.db", folder / "provider.db"
    with connection(merchant) as db:
        credit = credit_repository.find_credit_amount(db, oid)
    if credit is None:
        raise ValueError("a committed credit is required")
    amount, key = credit["amount"], f"return-{oid}"
    receipt, outcome = settle_provider(provider_path, key, amount)
    if stop_after_accept:
        raise SystemExit(75)
    with connection(merchant, write=True) as db:
        db.execute(
            "INSERT INTO confirmation VALUES(?,?,?) ON CONFLICT(order_id) DO NOTHING",
            (oid, amount, receipt),
        )
        saved = db.execute(
            "SELECT amount,receipt FROM confirmation WHERE order_id=?",
            (oid,),
        ).fetchone()
        if tuple(saved) != (amount, receipt):
            raise ValueError("local confirmation mismatch")
    return outcome


def counts(folder: Path) -> dict[str, list[int]]:
    """Sum and count payments and confirmations."""
    folder = Path(folder)
    result = {}
    for database, table in (("merchant.db", "confirmation"), ("provider.db", "payment")):
        with connection(folder / database) as db:
            result[table] = list(db.execute(COUNT_QUERIES[table]).fetchone())
    return result


def exercise(trials: int = 12) -> list[dict]:
    """Test recovery after a worker stops."""
    observations = []
    cmd_base = [sys.executable, "-m", "returnlab.payments.settlement"]
    for index in range(trials):
        with TemporaryDirectory() as work:
            folder = Path(work)
            initialise(folder)
            interrupted = run(
                [*cmd_base, "--worker", work, "--interrupt"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=15,
            )
            if interrupted.returncode != 75:
                raise RuntimeError(interrupted.stderr or "unexpected worker exit")
            before = counts(folder)
            recovery = run(
                [*cmd_base, "--worker", work],
                cwd=str(REPO_ROOT),
                check=True,
                capture_output=True,
                text=True,
                timeout=15,
            )
            replay = deliver(folder, 103)
            after = counts(folder)
            if (
                before != {"confirmation": [0, 0], "payment": [1, 95000]}
                or after != {"confirmation": [1, 95000], "payment": [1, 95000]}
                or recovery.stdout.strip() != "reconciled"
                or replay != "reconciled"
            ):
                raise RuntimeError("settlement counts did not reconcile")
            observations.append(
                dict(trial=index + 1, exit=75, before=before, after=after)
            )
    return observations


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--worker", type=Path)
    cli.add_argument("--interrupt", action="store_true")
    cli.add_argument("--trials", type=int, default=12)
    args = cli.parse_args()
    if args.worker:
        print(deliver(args.worker, 103, args.interrupt))
    else:
        print(json.dumps(exercise(args.trials), indent=2))


if __name__ == "__main__":
    main()

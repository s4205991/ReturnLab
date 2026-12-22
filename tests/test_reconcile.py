"""Payment recovery tests."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from returnlab.payments import reconciliation, settlement
from returnlab.persistence.database import connection
from returnlab.services import audit_service


class ReconciliationTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        settlement.initialise(self.path)
        self.merchant = self.path / "merchant.db"
        self.provider = self.path / "provider.db"
        self.expected = {103: (95000, "reviewer")}

    def interrupt(self):
        with self.assertRaises(SystemExit) as stopped:
            settlement.deliver(self.path, 103, stop_after_accept=True)
        self.assertEqual(stopped.exception.code, 75)
        self.assertEqual(
            settlement.counts(self.path),
            {"payment": [1, 95000], "confirmation": [0, 0]},
        )

    def test_K01_correct_ledger_and_rejected_replay(self):
        with connection(self.merchant, write=True) as db:
            audit_service.audit(db, "reviewer", "approve", 409, 103)
            reconciliation.check_ledger(db, self.expected)

    def test_K02_same_count_wrong_actor_order_action_or_status(self):
        with connection(self.merchant, write=True) as db:
            for field, value in (
                ("actor", "linh"),
                ("order_id", 101),
                ("action", "request"),
                ("result", 409),
            ):
                with self.subTest(field=field):
                    db.execute("SAVEPOINT change_one")
                    # Only fixed column names enter SQL.
                    db.execute(f"UPDATE audit SET {field}=?", (value,))
                    self.assertEqual(
                        db.execute("SELECT count(*) FROM audit").fetchone()[0],
                        1,
                    )
                    with self.assertRaisesRegex(reconciliation.ReviewRequired, "audit"):
                        reconciliation.check_ledger(db, self.expected)
                    db.execute("ROLLBACK TO change_one")
                    db.execute("RELEASE change_one")

    def test_K03_missing_or_duplicate_success_event(self):
        with connection(self.merchant, write=True) as db:
            audit_service.audit(db, "reviewer", "approve", 201, 103)
            with self.assertRaisesRegex(reconciliation.ReviewRequired, "audit"):
                reconciliation.check_ledger(db, self.expected)
            db.execute("DELETE FROM audit")
            with self.assertRaisesRegex(reconciliation.ReviewRequired, "audit"):
                reconciliation.check_ledger(db, self.expected)

    def test_K04_retained_receipt_and_replay(self):
        self.interrupt()
        self.assertEqual(reconciliation.recover(self.path, 103), "confirmed")
        self.assertEqual(reconciliation.recover(self.path, 103), "already confirmed")
        self.assertEqual(
            settlement.counts(self.path),
            {"confirmation": [1, 95000], "payment": [1, 95000]},
        )

    def test_K05_missing_provider_record_stops_automatic_recovery(self):
        self.interrupt()
        with connection(self.provider, write=True) as db:
            db.execute("DELETE FROM payment")
        with self.assertRaisesRegex(reconciliation.ReviewRequired, "unavailable"):
            reconciliation.recover(self.path, 103)
        self.assertEqual(
            settlement.counts(self.path),
            {"confirmation": [0, 0], "payment": [0, 0]},
        )

    def test_K06_conflicting_confirmation_is_preserved(self):
        self.interrupt()
        with connection(self.merchant, write=True) as db:
            db.execute("INSERT INTO confirmation VALUES(103,95000,'other')")
        with self.assertRaisesRegex(reconciliation.ReviewRequired, "Conflicting"):
            reconciliation.recover(self.path, 103)
        with connection(self.merchant) as db:
            self.assertEqual(
                db.execute("SELECT receipt FROM confirmation").fetchone()[0],
                "other",
            )

    def test_K07_wrong_provider_amount_requires_review(self):
        self.interrupt()
        with connection(self.provider, write=True) as db:
            db.execute("UPDATE payment SET amount=96000")
        with self.assertRaisesRegex(reconciliation.ReviewRequired, "Unmatched"):
            reconciliation.recover(self.path, 103)
        self.assertEqual(
            settlement.counts(self.path),
            {"confirmation": [0, 0], "payment": [1, 96000]},
        )

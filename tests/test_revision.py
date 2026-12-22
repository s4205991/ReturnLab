"""Access and settlement tests."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from returnlab.exceptions import Reject
from returnlab.payments.settlement import accept, counts, deliver, initialise
from returnlab.persistence.database import connection
from returnlab.web.application import Portal
from tests.support.harness import Lab


class Revisions(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.lab = Lab(self.temp.name)
        self.now = 1000
        self.lab.app = Portal(
            self.lab.path,
            roles={"reviewer": "customer", "mai": "reviewer"},
            clock=lambda: self.now,
        )
        self.lab.users = {name: self.lab.app.issue(name) for name in self.lab.app.roles}

    def test_B05_identity_without_role(self):
        self.assertEqual(
            self.lab.send("reviewer", "/approve", {"id": 103}, post=True).status,
            403,
        )
        self.assertEqual(
            self.lab.send("mai", "/approve", {"id": 103}, post=True).status,
            201,
        )

    def test_B06_missing_unexposed_and_replay(self):
        statuses = [
            self.lab.send("mai", "/approve", {"id": oid}, post=True).status
            for oid in (999, 101, 103, 103)
        ]
        self.assertEqual(statuses, [404, 404, 201, 409])

    def test_B07_state_monotonicity_and_immutability(self):
        self.assertEqual(
            self.lab.send("mai", "/approve", {"id": 103}, post=True).status,
            201,
        )
        for bad_sql in (
            "UPDATE orders SET state='pending' WHERE id=103",
            "UPDATE orders SET state='paid' WHERE id=103",
            "UPDATE orders SET paid=1000 WHERE id=101",
            "UPDATE orders SET owner='mai' WHERE id=101",
        ):
            with self.assertRaisesRegex(sqlite3.IntegrityError, "invalid state regression"):
                with connection(self.lab.path, write=True) as db:
                    db.execute(bad_sql)

    def test_B08_pending_list_uses_session_role_not_account_name(self):
        for actor in (None, "reviewer"):
            home = self.lab.send(actor, "/")
            self.assertEqual(home.status, 200)
            self.assertNotIn("Pending returns", home.text)
            self.assertNotIn("Canvas case", home.text)
            self.assertNotIn('href="/order?id=103"', home.text)

        home = self.lab.send("mai", "/")
        self.assertEqual(home.status, 200)
        self.assertIn('href="/order?id=103"', home.text)
        self.assertIn("95,000 VND", home.text)
        self.assertNotIn('href="/order?id=101"', home.text)
        self.assertNotIn('href="/order?id=102"', home.text)
        self.assertNotIn('action="/approve"', home.text)

    def test_C04_actor_html_escaping_and_control_chars(self):
        actor_name = "<b>linh</b>"
        self.lab.app = Portal(
            self.lab.path,
            roles={actor_name: "customer"},
            clock=lambda: self.now,
        )
        self.lab.users = {actor_name: self.lab.app.issue(actor_name)}
        home = self.lab.send(actor_name, "/")
        self.assertEqual(home.status, 200)
        self.assertIn("&lt;b&gt;linh&lt;/b&gt;", home.text)
        self.assertNotIn(actor_name, home.text)
        self.assertIn("You have no orders yet.", home.text)
        self.assertNotIn('href="/order?id=', home.text)
        self.assertEqual(
            self.lab.send(actor_name, "/search", {"q": "tote\x1b[31m"}).status,
            400,
        )
        self.assertEqual(
            self.lab.send(
                actor_name,
                "/request",
                {"id": 101, "reason": "bad\x07note"},
                post=True,
            ).status,
            400,
        )

    def test_D05_referer_fallback_and_strict_route_params(self):
        bad_ref = self.lab.send(
            "mai",
            "/approve",
            {"id": 103},
            post=True,
            extra={"HTTP_REFERER": "https://evil.invalid/form"},
        )
        self.assertEqual(bad_ref.status, 403)
        good_ref = self.lab.send(
            "mai",
            "/approve",
            {"id": 103},
            post=True,
            extra={"HTTP_REFERER": self.lab.app.origin + "/order?id=103"},
        )
        self.assertEqual(good_ref.status, 201)
        self.assertEqual(self.lab.send("mai", "/", {"unexpected": "1"}).status, 400)
        self.assertEqual(self.lab.send(None, "/", {"unexpected": "1"}).status, 400)
        self.assertEqual(
            self.lab.send("mai", "/logout", {"extra": "1"}, post=True).status,
            400,
        )

    def test_F06_throttle_and_recovery(self):
        def sign(code):
            return self.lab.send(
                None,
                "/signin",
                {"code": code},
                post=True,
                origin=self.lab.app.origin,
            )

        for _ in range(5):
            self.assertEqual(sign("invalid").status, 403)
        key = next(iter(self.lab.app.codes))
        blocked = sign(key)
        self.assertEqual((blocked.status, blocked.headers["Retry-After"]), (429, "60"))
        self.now += 59
        self.assertEqual(sign(key).status, 429)
        self.now += 1
        self.assertEqual(sign(key).status, 200)

    def test_F07_unused_code_expires(self):
        code = next(iter(self.lab.app.codes))
        self.now += 600
        with self.assertRaises(Reject) as caught:
            self.lab.app.redeem(code)
        self.assertEqual(caught.exception.code, 403)

    def test_F08_session_eviction_and_truncated_body(self):
        self.assertEqual(len(self.lab.app.sessions), 2)
        self.now += 901
        self.assertEqual(self.lab.send("mai", "/order", {"id": 103}).status, 401)
        self.assertEqual(len(self.lab.app.sessions), 0)
        self.lab.users["mai"] = self.lab.app.issue("mai")
        trunc = self.lab.send(
            "mai",
            "/approve",
            {"id": 103},
            post=True,
            extra={"CONTENT_LENGTH": "99", "wsgi.input": BytesIO(b"short")},
        )
        self.assertEqual(trunc.status, 400)


class Settlement(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        initialise(self.folder)

    def test_J01_uncredited_order_blocked(self):
        with self.assertRaises(ValueError):
            deliver(self.folder, 101)
        self.assertEqual(counts(self.folder)["payment"], [0, 0])

    def test_J02_stable_key_and_amount_binding(self):
        provider = self.folder / "provider.db"
        first = accept(provider, "return-103", 95000)
        self.assertEqual(first, accept(provider, "return-103", 95000))
        with self.assertRaises(ValueError):
            accept(provider, "return-103", 96000)
        self.assertEqual(counts(self.folder)["payment"], [1, 95000])

    def test_J03_confirmation_reconciles(self):
        with self.assertRaises(SystemExit):
            deliver(self.folder, 103, True)
        self.assertEqual(
            counts(self.folder),
            {"confirmation": [0, 0], "payment": [1, 95000]},
        )
        self.assertEqual(deliver(self.folder, 103), "reconciled")
        self.assertEqual(
            counts(self.folder),
            {"confirmation": [1, 95000], "payment": [1, 95000]},
        )

    def test_J04_concurrent_delivery_and_fk_backstop(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = sorted(pool.map(lambda _: deliver(self.folder, 103), range(4)))
        self.assertEqual(outcomes, ["accepted", "reconciled", "reconciled", "reconciled"])
        self.assertEqual(
            counts(self.folder),
            {"confirmation": [1, 95000], "payment": [1, 95000]},
        )
        with self.assertRaises(sqlite3.IntegrityError):
            with connection(self.folder / "merchant.db", write=True) as db:
                db.execute("INSERT INTO confirmation VALUES(101, 320000, 'forged-receipt')")

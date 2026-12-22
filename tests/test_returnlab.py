"""Order and security tests."""

from dataclasses import replace
import sqlite3
from unittest import TestCase, main
from unittest.mock import patch

from returnlab.payments.reconciliation import check_ledger
from returnlab.persistence.database import connection
from tests.support.concurrency import run_arm
from tests.support.harness import lab


CUSTOMER_ORDERS = {
    "linh": {101, 103, 105, 107, 109, 111},
    "minh": {102, 104, 106, 108, 110, 112},
    "nhi": {113, 114, 115, 116, 117, 118},
    "yen": {119, 120, 121, 122, 123, 124},
}
PENDING_ORDERS = {103, 104, 105, 110, 116, 119, 120, 122}
INITIAL_CREDITS = {106: 425000, 107: 1250000, 108: 165000, 114: 135000, 118: 155000, 124: 420000}


class ReturnTests(TestCase):
    def setUp(self):
        fixture = lab()
        self.l = fixture.__enter__()
        self.addCleanup(fixture.__exit__, None, None, None)
        self.send = self.l.send
        self.initial = self.l.snapshot()

    def test_A01_bound_quote(self):
        r = self.send("linh", "/search", {"q": "O'Brien"})
        self.assertEqual(r.status, 200)
        self.assertIn("#101", r.text)
        self.assertNotIn("#102", r.text)

    def test_A02_injection_literal(self):
        r = self.send("linh", "/search", {"q": "' OR 1=1 --"})
        self.assertEqual(r.status, 200)
        self.assertIn("0 matches", r.text)
        self.assertNotIn("sqlite", r.text.lower())
        self.assertEqual(self.l.snapshot(), self.initial)

    def test_A03_empty_and_wildcard(self):
        for customer in CUSTOMER_ORDERS:
            self.assertIn("6 matches", self.send(customer, "/search", {"q": ""}).text)
        scarves = self.send("linh", "/search", {"q": "scarf"}).text
        self.assertIn("#109", scarves)
        self.assertNotIn("#102", scarves)
        self.assertIn("0 matches", self.send("linh", "/search", {"q": "%"}).text)
        self.assertIn("0 matches", self.send("reviewer", "/search", {"q": ""}).text)

    def test_A04_strict_id_and_duplicate(self):
        for oid in ("0", "-1", "1e2", "000101", "1 OR 1", "9" * 40, "１０１"):
            self.assertEqual(self.send("linh", "/order", {"id": oid}).status, 400)
        self.assertEqual(self.send("linh", "/order", raw="id=101&id=102").status, 400)

    def test_B01_read_matrix(self):
        allow = {**CUSTOMER_ORDERS, "reviewer": PENDING_ORDERS | INITIAL_CREDITS.keys()}
        for user, ids in allow.items():
            for oid in [*range(101, 125), 999]:
                with self.subTest(user=user, oid=oid):
                    r = self.send(user, "/order", {"id": oid})
                    self.assertEqual(r.status, 200 if oid in ids else 404)
                    if oid not in ids:
                        self.assertNotIn("VND", r.text)

    def test_B02_unknown_and_foreign_indistinguishable_body(self):
        a = self.send("linh", "/order", {"id": 102})
        b = self.send("linh", "/order", {"id": 999})
        self.assertEqual((a.status, a.text), (b.status, b.text))

    def test_B03_cross_owner_write(self):
        r = self.send("minh", "/request", {"id": 101, "reason": "test"}, post=True)
        self.assertEqual(r.status, 404)
        self.assertEqual(self.l.snapshot(), self.initial)

    def test_B04_role_and_amount_forgery(self):
        for extra in ({"amount": "1"}, {"actor": "reviewer"}, {"role": "admin"}):
            self.assertEqual(
                self.send("linh", "/approve", dict(id=103, **extra), post=True).status,
                400,
            )
        self.assertEqual(self.send("linh", "/approve", {"id": 103}, post=True).status, 403)
        self.assertEqual(self.l.snapshot(), self.initial)

    def test_B09_pending_list_tracks_requests_and_approvals(self):
        request = {"id": 102, "reason": "Wrong colour"}
        self.assertEqual(self.send("minh", "/request", request, post=True).status, 201)
        home = self.send("reviewer", "/").text
        pending = sorted(PENDING_ORDERS | {102})
        for oid in pending:
            self.assertIn(f'href="/order?id={oid}"', home)
        names = {"linh": "Linh", "minh": "Minh", "nhi": "Nhi", "yen": "Yến"}
        for user, owned in CUSTOMER_ORDERS.items():
            for oid in owned.intersection(pending):
                row = home.split(f'href="/order?id={oid}"', 1)[1].split("</a>", 1)[0]
                self.assertIn(f"Customer: {names[user]}", row)
        self.assertNotIn(request["reason"], home)
        self.assertNotIn("Indigo scarf", self.send("linh", "/").text)

        for oid in pending:
            detail = self.send("reviewer", "/order", {"id": oid})
            self.assertIn('action="/approve"', detail.text)
            result = self.send("reviewer", "/approve", {"id": oid}, post=True)
            self.assertEqual(result.status, 201)
            home = self.send("reviewer", "/").text
            self.assertNotIn(f'href="/order?id={oid}"', home)
        self.assertIn("No returns are waiting for review.", home)

    def test_B10_customer_home_lists_only_owned_orders(self):
        for user, owned in CUSTOMER_ORDERS.items():
            with self.subTest(user=user):
                home = self.send(user, "/")
                self.assertEqual(home.status, 200)
                self.assertNotIn("Pending returns", home.text)
                self.assertNotIn('class="order-customer"', home.text)
                self.assertEqual(home.text.count('href="/order?id='), len(owned))
                for oid in owned:
                    self.assertIn(f'href="/order?id={oid}"', home.text)
        self.assertEqual(self.send("linh", "/", {"owner": "minh"}).status, 400)

    def test_B11_customer_home_tracks_return_status(self):
        def check_status(state):
            home = self.send("linh", "/").text
            row = home.split('href="/order?id=101"', 1)[1].split("</a>", 1)[0]
            self.assertIn("O&#x27;Brien tote", row)
            self.assertIn("320,000 VND", row)
            self.assertIn(f'data-state="{state}"', row)

        check_status("paid")
        data = {"id": 101, "reason": "Wrong size"}
        self.assertEqual(self.send("linh", "/request", data, post=True).status, 201)
        check_status("pending")
        self.assertEqual(self.send("reviewer", "/approve", {"id": 101}, post=True).status, 201)
        check_status("credited")

    def test_C01_stored_markup(self):
        msg = '<b title="x">A & B</b>'
        self.assertEqual(
            self.send("linh", "/request", {"id": 101, "reason": msg}, post=True).status,
            201,
        )
        self.assertEqual(self.l.sql("SELECT reason FROM orders WHERE id=101"), [(msg,)])
        for user in ("linh", "reviewer"):
            r = self.send(user, "/order", {"id": 101})
            self.assertIn("&lt;b title=&quot;x&quot;&gt;A &amp; B&lt;/b&gt;", r.text)
            self.assertNotIn(msg, r.text)

    def test_C02_response_headers(self):
        for user in ("linh", None):
            r = self.send(user, "/order", {"id": 101})
            self.assertIn("default-src 'none'", r.headers["Content-Security-Policy"])
            self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
            self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(r.headers["Cache-Control"], "no-store")
            self.assertEqual(r.headers["Referrer-Policy"], "same-origin")

    def test_C03_unicode_and_length_boundary(self):
        for reason in ("", " " * 5, "a" * 241, "a\x00b"):
            self.assertEqual(
                self.send("linh", "/request", {"id": 101, "reason": reason}, post=True).status,
                400,
            )
        note = "Đổi màu. " + "a" * 231
        self.assertEqual(len(note), 240)
        self.assertEqual(
            self.send("linh", "/request", {"id": 101, "reason": note}, post=True).status,
            201,
        )
        self.assertIn(note, self.send("reviewer", "/order", {"id": 101}).text)

    def test_C05_pending_product_is_escaped(self):
        with connection(self.l.path, write=True) as db:
            db.execute("UPDATE orders SET product=? WHERE id=103", ("<b>A & B</b>",))
        for user in ("reviewer", "linh"):
            home = self.send(user, "/").text
            self.assertIn("&lt;b&gt;A &amp; B&lt;/b&gt;", home)
            self.assertNotIn("<b>A & B</b>", home)

    def test_D01_absent_csrf(self):
        self.assertEqual(
            self.send("reviewer", "/approve", {"id": 103}, post=True, csrf=False).status,
            403,
        )
        self.assertEqual(self.l.snapshot(), self.initial)
        self.assertEqual(
            self.l.sql("SELECT action,result FROM audit ORDER BY event_id"),
            [("approve", 201)] * len(INITIAL_CREDITS) + [("csrf", 403)],
        )

    def test_D02_wrong_session_token(self):
        for token in (self.l.users["minh"][1].token, "wrong", "♥"):
            self.assertEqual(
                self.send("reviewer", "/approve", {"id": 103, "csrf": token}, post=True).status,
                403,
            )
        self.assertEqual(self.l.snapshot(), self.initial)

    def test_D03_wrong_origin_even_with_valid_token(self):
        r = self.send(
            "reviewer",
            "/approve",
            {"id": 103},
            post=True,
            origin="https://example.invalid",
        )
        self.assertEqual(r.status, 403)
        self.assertEqual(self.l.snapshot(), self.initial)

    def test_D04_no_get_side_effect(self):
        self.assertEqual(self.send("reviewer", "/approve", {"id": 103}).status, 405)
        self.assertEqual(self.l.snapshot(), self.initial)

    def test_E01_happy_path_and_replay(self):
        q = {"id": 101, "reason": "Small"}
        self.assertEqual(self.send("linh", "/request", q, post=True).status, 201)
        self.assertEqual(self.send("linh", "/request", q, post=True).status, 409)
        for status in (201, 409):
            self.assertEqual(
                self.send("reviewer", "/approve", {"id": 101}, post=True).status,
                status,
            )
        self.assertEqual(self.l.snapshot()[1], [(101, 320000)] + sorted(INITIAL_CREDITS.items()))
        self.assertEqual(
            self.l.sql("SELECT result FROM audit ORDER BY event_id"),
            [(201,)] * len(INITIAL_CREDITS) + [(201,), (409,), (201,), (409,)],
        )

    def test_E02_skip_request(self):
        self.assertEqual(self.send("reviewer", "/approve", {"id": 101}, post=True).status, 404)
        self.assertEqual(self.l.snapshot(), self.initial)

    def test_E03_audit_failure_rolls_back_credit(self):
        with patch(
            "returnlab.persistence.audit_repository.insert_audit",
            side_effect=sqlite3.OperationalError("synthetic fault"),
        ):
            r = self.send("reviewer", "/approve", {"id": 103}, post=True)
        self.assertEqual(r.status, 503)
        self.assertNotIn("synthetic fault", r.text)
        self.assertEqual(self.l.snapshot(), self.initial)
        self.assertEqual(self.l.sql("SELECT count(*) FROM audit"), [(len(INITIAL_CREDITS),)])

    def test_E04_pk_backstop(self):
        self.assertEqual(self.send("reviewer", "/approve", {"id": 103}, post=True).status, 201)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "UNIQUE"):
            with connection(self.l.path, True) as db:
                db.execute("INSERT INTO credits VALUES(103,95000)")
        self.assertEqual(self.l.snapshot()[1], [(103, 95000)] + sorted(INITIAL_CREDITS.items()))

    def test_E05_amount_backstop(self):
        with self.assertRaisesRegex(sqlite3.IntegrityError, "FOREIGN KEY"):
            with connection(self.l.path, True) as db:
                db.execute("UPDATE orders SET state='credited' WHERE id=103")
                db.execute("INSERT INTO credits VALUES(103,1)")
        self.assertEqual(self.l.snapshot(), self.initial)

    def test_E06_state_backstop(self):
        with self.assertRaisesRegex(sqlite3.IntegrityError, "invalid transition"):
            with connection(self.l.path, True) as db:
                db.execute("INSERT INTO credits VALUES(101,320000)")

    def test_E07_concurrent_approval(self):
        self.assertEqual(run_arm("guarded", 8)["entries"], 1)

    def test_E08_comparison_detects_duplicates(self):
        self.assertEqual(run_arm("split", 8)["entries"], 8)

    def test_E09_state_guard_alone(self):
        s = run_arm("recheck", 8)
        self.assertEqual((s["entries"], s["state_reject"], s["unique_reject"]), (1, 7, 0))

    def test_E10_unique_index_alone(self):
        s = run_arm("unique", 8)
        self.assertEqual((s["entries"], s["state_reject"], s["unique_reject"]), (1, 0, 7))

    def test_E11_sample_returns_and_credits(self):
        for oid, state, reason in self.initial[0]:
            self.assertEqual(bool(reason.strip()), state in ("pending", "credited"))
        with connection(self.l.path) as db:
            check_ledger(db, {oid: (price, "reviewer") for oid, price in INITIAL_CREDITS.items()})
        self.assertEqual(self.send("reviewer", "/approve", {"id": 106}, post=True).status, 409)
        self.assertEqual(self.l.snapshot(), self.initial)

    def test_F01_login_origin_and_one_use(self):
        code = next(iter(self.l.app.codes))

        def sign(origin):
            return self.send(None, "/signin", {"code": code}, post=True, origin=origin)

        self.assertEqual(sign(None).status, 403)
        self.assertEqual(sign("http://example.invalid").status, 403)
        r = sign(self.l.app.origin)
        self.assertEqual(r.status, 200)
        for marker in ("HttpOnly", "SameSite=Strict", "Max-Age=900"):
            self.assertIn(marker, r.headers["Set-Cookie"])
        self.assertEqual(sign(self.l.app.origin).status, 403)

    def test_F02_expired_and_forged_session(self):
        key, sess = self.l.users["linh"]
        self.l.app.sessions[key] = replace(sess, expires=0)
        for cookie in ("rlsid=" + key, "rlsid=reviewer", "invalid", ""):
            self.assertEqual(
                self.send(None, "/order", {"id": 101}, extra={"HTTP_COOKIE": cookie}).status,
                401,
            )

    def test_F03_logout_revokes_session(self):
        self.assertEqual(self.send("linh", "/logout", post=True).status, 200)
        self.assertEqual(self.send("linh", "/order", {"id": 101}).status, 401)

    def test_F04_body_and_media_type(self):
        for extra, code in (
            ({"CONTENT_LENGTH": "5000"}, 413),
            ({"CONTENT_TYPE": "text/plain"}, 415),
            ({"CONTENT_LENGTH": "-1"}, 400),
            ({"HTTP_HOST": "example.invalid"}, 400),
        ):
            self.assertEqual(
                self.send("linh", "/request", post=True, extra=extra).status,
                code,
            )
        self.assertEqual(self.l.snapshot(), self.initial)

    def test_F05_audit_minimisation(self):
        marker = "PRIVATE_NOTE_XYZ"
        self.assertEqual(
            self.send("linh", "/request", {"id": 101, "reason": marker}, post=True).status,
            201,
        )
        data = str(self.l.sql("SELECT * FROM audit"))
        for secret in (marker, self.l.users["linh"][0], self.l.users["linh"][1].token):
            self.assertNotIn(secret, data)
        self.assertIn("request", data)


if __name__ == "__main__":
    main()

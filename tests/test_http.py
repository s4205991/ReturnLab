"""Test returns over HTTP."""

from contextlib import closing, contextmanager
from html.parser import HTMLParser
from http.client import HTTPConnection
from http.cookiejar import CookieJar
import json
from pathlib import Path
from socket import create_connection
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from returnlab.config import SESSION_COOKIE_NAME
from returnlab.persistence.database import connection
from returnlab.persistence.seed import CORE_ORDERS, initialise
from returnlab.web.application import Portal
from returnlab.web.server import Quiet, create_server


class FormReader(HTMLParser):
    ALLOWED_TAGS = {
        "html",
        "meta",
        "title",
        "style",
        "header",
        "main",
        "h1",
        "p",
        "a",
        "ul",
        "li",
        "form",
        "input",
        "label",
        "textarea",
        "button",
    }

    def __init__(self):
        super().__init__()
        self.token = self.reason = ""
        self.inside = False
        self.children = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if self.inside or tag not in self.ALLOWED_TAGS:
            self.children.append(tag)
        if tag == "input" and values.get("name") == "csrf":
            self.token = values["value"]
        if tag == "p" and values.get("id") == "reason":
            self.inside = True

    def handle_data(self, data):
        if self.inside:
            self.reason += data

    def handle_endtag(self, tag):
        if tag == "p":
            self.inside = False


@contextmanager
def running_server():
    with TemporaryDirectory() as folder:
        path = Path(folder) / "http.db"
        initialise(path, orders=CORE_ORDERS)
        app = Portal(path)
        with create_server(app) as httpd:
            thread = Thread(
                target=httpd.serve_forever,
                kwargs={"poll_interval": 0.02},
                daemon=True,
            )
            thread.start()
            try:
                yield app, httpd.server_address
            finally:
                httpd.shutdown()
                thread.join(timeout=3)


def exercise():
    with running_server() as (app, _):
        clients = {
            user: build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))
            for user in app.roles
        }

        def visit(user, route, form=None):
            body = urlencode(form).encode() if form is not None else None
            req = Request(
                app.origin + route,
                data=body,
                headers={"Origin": app.origin},
            )
            try:
                res = clients[user].open(req, timeout=5)
            except HTTPError as exc:
                res = exc
            with res:
                reader = FormReader()
                reader.feed(res.read().decode("utf-8"))
                return res.code, reader

        results = {}
        for code, user in list(app.codes.items()):
            results["login_" + user] = visit(user, "/signin", {"code": code})[0]
        results["other_customer"] = visit("minh", "/order?id=101")[0]
        results["owner"], customer = visit("linh", "/order?id=101")
        msg = '<b title="X">Đổi & trả</b>'
        results["request"] = visit(
            "linh",
            "/request",
            {"csrf": customer.token, "id": 101, "reason": msg},
        )[0]
        results["review"], reviewer = visit("reviewer", "/order?id=101")
        results["text_preserved"] = reviewer.reason == msg
        results["nested_tags"] = reviewer.children
        results["no_token"] = visit("reviewer", "/approve", {"id": 101})[0]
        for key in ("approved", "replay"):
            results[key] = visit(
                "reviewer",
                "/approve",
                {"id": 101, "csrf": reviewer.token},
            )[0]
        with connection(app.database) as db:
            results["credits"] = [
                list(row) for row in db.execute("SELECT * FROM credits")
            ]
        return results


EXPECTED = {
    "login_linh": 200,
    "login_minh": 200,
    "login_nhi": 200,
    "login_yen": 200,
    "login_reviewer": 200,
    "other_customer": 404,
    "owner": 200,
    "request": 201,
    "review": 200,
    "text_preserved": True,
    "nested_tags": [],
    "no_token": 403,
    "approved": 201,
    "replay": 409,
    "credits": [[101, 320000]],
}


class SocketTest(TestCase):
    def test_H01_http_cookie_form_storage_and_replay(self):
        self.assertEqual(exercise(), EXPECTED)

    def test_H02_idle_browser_does_not_block_another_session(self):
        with running_server() as (app, address):
            customer_key, _ = app.issue("linh")
            reviewer_key, _ = app.issue("reviewer")
            with (
                closing(HTTPConnection(*address, timeout=2)) as first,
                closing(HTTPConnection(*address, timeout=2)) as second,
            ):
                # A browser can connect before it has a request to send.
                first.connect()
                second.request(
                    "GET", "/", headers={"Cookie": f"{SESSION_COOKIE_NAME}={reviewer_key}"}
                )
                with second.getresponse() as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn(b"Pending returns", response.read())

                first.request(
                    "GET", "/", headers={"Cookie": f"{SESSION_COOKIE_NAME}={customer_key}"}
                )
                with first.getresponse() as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn(b"Orders for linh", response.read())

    @patch.object(Quiet, "timeout", 0.2)
    def test_H03_unused_connection_is_closed(self):
        with running_server() as (_, address):
            with create_connection(address, timeout=2) as idle:
                self.assertEqual(idle.recv(1), b"")

    @patch.object(Quiet, "timeout", 0.2)
    def test_H04_stalled_form_returns_request_timeout(self):
        with running_server() as (app, address):
            with closing(HTTPConnection(*address, timeout=2)) as client:
                client.request(
                    "POST",
                    "/signin",
                    body=b"code=",
                    headers={
                        "Origin": app.origin,
                        "Content-Type": "application/x-www-form-urlencoded",
                        "Content-Length": "10",
                    },
                )
                with client.getresponse() as response:
                    self.assertEqual(response.status, 408)
                self.assertFalse(app.failures)


if __name__ == "__main__":
    result = exercise()
    print(json.dumps(result, indent=2))
    if result != EXPECTED:
        raise SystemExit("HTTP smoke test failed")

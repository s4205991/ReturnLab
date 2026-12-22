"""Test returns over HTTP."""

from html.parser import HTMLParser
from http.cookiejar import CookieJar
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener
from wsgiref.simple_server import make_server

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from returnlab.persistence.database import connection
from returnlab.persistence.seed import CORE_ORDERS, initialise
from returnlab.web.application import Portal
from returnlab.web.server import Quiet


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


def exercise():
    with TemporaryDirectory() as folder:
        path = Path(folder) / "http.db"
        initialise(path, orders=CORE_ORDERS)
        app = Portal(path)
        with make_server("127.0.0.1", 0, app, handler_class=Quiet) as httpd:
            app.origin = f"http://127.0.0.1:{httpd.server_port}"
            thread = Thread(
                target=httpd.serve_forever,
                kwargs={"poll_interval": 0.02},
                daemon=True,
            )
            thread.start()
            try:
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
                with connection(path) as db:
                    results["credits"] = [
                        list(row) for row in db.execute("SELECT * FROM credits")
                    ]
                return results
            finally:
                httpd.shutdown()
                thread.join(timeout=3)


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


if __name__ == "__main__":
    result = exercise()
    print(json.dumps(result, indent=2))
    if result != EXPECTED:
        raise SystemExit("HTTP smoke test failed")

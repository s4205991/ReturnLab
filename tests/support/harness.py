"""Local WSGI test client."""

from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults

from returnlab.persistence.database import connection
from returnlab.persistence.seed import initialise
from returnlab.web.application import Portal


@dataclass
class Response:
    status: int
    text: str
    headers: dict


class Lab:
    def __init__(self, folder):
        self.path = Path(folder) / "returns.db"
        initialise(self.path)
        self.app = Portal(self.path)
        self.users = {a: self.app.issue(a) for a in self.app.roles}

    def send(
        self,
        who,
        path,
        data=None,
        *,
        post=False,
        csrf=True,
        origin=None,
        raw=None,
        extra=None,
    ):
        env = {}
        setup_testing_defaults(env)
        env.update(
            PATH_INFO=path,
            REQUEST_METHOD="POST" if post else "GET",
            HTTP_HOST=self.app.origin.split("//")[1],
        )
        values = dict(data or {})
        if who is not None:
            key, session = self.users[who]
            env["HTTP_COOKIE"] = "rlsid=" + key
            if post and csrf:
                values.setdefault("csrf", session.token)
        encoded = raw if raw is not None else urlencode(values)
        if post:
            env["CONTENT_TYPE"] = "application/x-www-form-urlencoded"
            env["CONTENT_LENGTH"] = str(len(encoded))
            env["wsgi.input"] = BytesIO(encoded.encode("ascii"))
        else:
            env["QUERY_STRING"] = encoded
        if origin:
            env["HTTP_ORIGIN"] = origin
        env.update(extra or {})
        res = {}

        def start(status, headers):
            res.update(status=int(status.split()[0]), headers=dict(headers))

        text = b"".join(self.app(env, start)).decode("utf-8")
        return Response(text=text, **res)

    def sql(self, statement, args=()):
        with connection(self.path) as db:
            return [tuple(row) for row in db.execute(statement, args)]

    def snapshot(self):
        return [
            self.sql("SELECT id,state,reason FROM orders ORDER BY id"),
            self.sql("SELECT order_id,amount FROM credits ORDER BY order_id"),
        ]


@contextmanager
def lab():
    with TemporaryDirectory(prefix="returnlab-") as folder:
        yield Lab(folder)

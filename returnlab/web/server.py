"""Local web server."""

from pathlib import Path
import tempfile
from wsgiref.simple_server import WSGIRequestHandler, make_server

from returnlab.config import LOOPBACK_HOST
from returnlab.persistence.seed import initialise
from returnlab.web.application import Portal


class Quiet(WSGIRequestHandler):
    """Keep order IDs and queries out of logs."""

    def log_message(self, *args):
        pass


def main() -> None:
    """Start a local server with a temporary database."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "lab.sqlite"
        initialise(path)
        portal = Portal(path)
        with make_server(LOOPBACK_HOST, 0, portal, handler_class=Quiet) as server:
            portal.origin = f"http://{LOOPBACK_HOST}:{server.server_port}"
            print("Private local simulation only. Stop with Ctrl+C. Open", portal.origin)
            print("Use separate browser profiles. Keep these one-use codes off screen.")
            for code, actor in portal.codes.items():
                print(actor, code)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass

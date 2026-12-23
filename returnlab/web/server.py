"""Local web server."""

from pathlib import Path
from socketserver import ThreadingMixIn
import tempfile
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from returnlab.config import HTTP_IDLE_TIMEOUT_SECONDS, LOOPBACK_HOST
from returnlab.persistence.seed import initialise
from returnlab.web.application import Portal


class ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
    """Let other browsers proceed while a preconnected socket is idle."""

    # Wait for active requests before the temporary database is removed.
    daemon_threads = False


class Quiet(WSGIRequestHandler):
    """Keep order IDs and queries out of logs."""

    timeout = HTTP_IDLE_TIMEOUT_SECONDS

    def handle(self) -> None:
        try:
            super().handle()
        except (TimeoutError, ConnectionError):
            # Browsers may open a connection and never send a request.
            return

    def log_message(self, *args):
        pass


def create_server(portal: Portal) -> ThreadedWSGIServer:
    """Bind the portal to one local origin shared by all browser profiles."""

    def application(env, start_response):
        # wsgiref's request handler assumes a single-threaded server.
        env["wsgi.multithread"] = True
        return portal(env, start_response)

    server = make_server(
        LOOPBACK_HOST, 0, application, server_class=ThreadedWSGIServer, handler_class=Quiet
    )
    portal.origin = f"http://{LOOPBACK_HOST}:{server.server_port}"
    return server


def main() -> None:
    """Start a local server with a temporary database."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "lab.sqlite"
        initialise(path)
        portal = Portal(path)
        with create_server(portal) as server:
            print("Private local simulation only. Stop with Ctrl+C. Open", portal.origin)
            print("Open the same URL in two browsers or separate profiles.")
            print("Keep these one-use codes off screen.")
            for code, actor in portal.codes.items():
                print(actor, code)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass

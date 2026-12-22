"""WSGI responses."""

from http import HTTPStatus

from .views import render_document, render_status_heading


def finalize_response(
    status: int,
    text: str,
    headers: list[tuple[str, str]],
    start_response,
) -> list[bytes]:
    """Send headers and the encoded page."""
    content = text if text else render_status_heading(status)
    body = render_document(content)
    headers.append(("Content-Length", str(len(body))))
    start_response(f"{status} {HTTPStatus(status).phrase}", headers)
    return [body]

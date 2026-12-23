"""HTTP request parsing."""

import re

from returnlab.config import MAX_BODY
from returnlab.exceptions import Reject
from returnlab.security.csrf import enforce_post_origin_or_referer
from returnlab.security.validation import parse_fields

_CONTENT_LENGTH_PATTERN = re.compile(r"[0-9]{1,8}")
_FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"


def validate_host_origin(env: dict, expected_origin: str) -> None:
    """Match the host and scheme to the local origin."""
    scheme = env.get("wsgi.url_scheme", "http")
    if f"{scheme}://{env.get('HTTP_HOST', '')}" != expected_origin:
        raise Reject(400)


def parse_request_data(env: dict, method: str, expected_origin: str) -> dict[str, str]:
    """Read query or form fields."""
    raw = env.get("QUERY_STRING", "")
    if method == "POST":
        if raw:
            raise Reject(400)
        enforce_post_origin_or_referer(env, expected_origin)
        media_type = env.get("CONTENT_TYPE", "").split(";")[0].strip().lower()
        if media_type != _FORM_CONTENT_TYPE:
            raise Reject(415)
        size = env.get("CONTENT_LENGTH", "")
        if not _CONTENT_LENGTH_PATTERN.fullmatch(size):
            raise Reject(400)
        length = int(size)
        if length > MAX_BODY:
            raise Reject(413)
        try:
            chunk = env["wsgi.input"].read(length)
        except TimeoutError:
            raise Reject(408) from None
        if len(chunk) != length:
            raise Reject(400)
        try:
            raw = chunk.decode("ascii")
        except UnicodeError:
            raise Reject(400)
    return parse_fields(raw)

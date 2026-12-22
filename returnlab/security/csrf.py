"""Origin and CSRF checks."""

import secrets

from returnlab.exceptions import Reject


def origin_matches_referer(referer: str, expected_origin: str) -> bool:
    """Allow a missing or same-origin Referer."""
    if not referer:
        return True
    return referer == expected_origin or referer.startswith(expected_origin + "/")


def enforce_post_origin_or_referer(env: dict, expected_origin: str) -> None:
    """Check Origin first, then Referer if absent."""
    if "HTTP_ORIGIN" in env:
        if env["HTTP_ORIGIN"] != expected_origin:
            raise Reject(403)
    elif not origin_matches_referer(env.get("HTTP_REFERER", ""), expected_origin):
        raise Reject(403)


def enforce_exact_origin(env: dict, expected_origin: str) -> None:
    """Require a matching Origin at sign-in."""
    if env.get("HTTP_ORIGIN") != expected_origin:
        raise Reject(403)


def verify_csrf_token(submitted: str, expected_token: str) -> bool:
    """Compare CSRF tokens in constant time."""
    return submitted.isascii() and secrets.compare_digest(submitted, expected_token)

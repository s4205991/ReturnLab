"""HTTP security headers."""

from returnlab.config import CONTENT_SECURITY_POLICY, SIGNIN_WINDOW_SECONDS


def default_security_headers() -> list[tuple[str, str]]:
    """Set security headers for each response."""
    return [
        ("Content-Type", "text/html; charset=utf-8"),
        ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff"),
        ("X-Frame-Options", "DENY"),
        ("Content-Security-Policy", CONTENT_SECURITY_POLICY),
        ("Referrer-Policy", "same-origin"),
    ]


def append_retry_after(headers: list[tuple[str, str]]) -> None:
    """Add the retry delay for HTTP 429."""
    headers.append(("Retry-After", str(SIGNIN_WINDOW_SECONDS)))

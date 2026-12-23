"""App settings and limits."""

LOOPBACK_HOST = "127.0.0.1"
DEFAULT_ORIGIN = f"http://{LOOPBACK_HOST}:8000"
HTTP_IDLE_TIMEOUT_SECONDS = 5

MAX_BODY = 4096
MAX_FORM_FIELDS = 6
MAX_SEARCH_LENGTH = 100
MAX_REASON_LENGTH = 240

SIGNIN_CODE_BYTES = 24
SIGNIN_CODE_TTL_SECONDS = 600
SIGNIN_WINDOW_SECONDS = 60
SIGNIN_MAX_FAILURES = 5

SESSION_KEY_BYTES = 32
CSRF_TOKEN_BYTES = 32
SESSION_TTL_SECONDS = 900
SESSION_COOKIE_NAME = "rlsid"

DB_TIMEOUT_SECONDS = 5

DEFAULT_ROLES = {
    "linh": "customer",
    "minh": "customer",
    "nhi": "customer",
    "yen": "customer",
    "reviewer": "reviewer",
}
VALID_ROLES = frozenset({"customer", "reviewer"})

CUSTOMER_NAMES = {"linh": "Linh", "minh": "Minh", "nhi": "Nhi", "yen": "Yến"}

CONTENT_SECURITY_POLICY = (
    "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
    "frame-ancestors 'none'; form-action 'self'"
)

ACTIONS = {
    "/": "home",
    "/search": "search",
    "/order": "read",
    "/request": "request",
    "/approve": "approve",
    "/logout": "logout",
}
WRITE_ROUTES = frozenset({"/request", "/approve", "/logout"})
SIGNIN_ROUTE = "/signin"

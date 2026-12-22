"""Web routes."""

from returnlab.config import ACTIONS, SIGNIN_ROUTE, WRITE_ROUTES
from returnlab.exceptions import Reject
from returnlab.security.csrf import enforce_exact_origin, verify_csrf_token
from returnlab.security.session import format_expired_cookie, format_session_cookie
from returnlab.security.validation import (
    ensure_no_parameters,
    validate_approval_data,
    validate_order_query_data,
    validate_return_request_data,
    validate_search_data,
    validate_signin_data,
)
from returnlab.services import audit_service, credit_service, order_service, return_service
from returnlab.web.request import parse_request_data, validate_host_origin
from returnlab.web.views import (
    render_home,
    render_recorded,
    render_search_results,
    render_signed_in,
    render_signed_out,
    render_signin_prompt,
    view,
)


def validate_route_and_method(path: str, method: str) -> None:
    """Check the path and HTTP method."""
    if path not in ACTIONS and path != SIGNIN_ROUTE:
        raise Reject(404)
    expected_method = "POST" if (path in WRITE_ROUTES or path == SIGNIN_ROUTE) else "GET"
    if method != expected_method:
        raise Reject(405)


def dispatch_request(portal, env: dict, headers: list[tuple[str, str]]) -> tuple[int, str]:
    """Validate and route the request."""
    validate_host_origin(env, portal.origin)
    path, method = env["PATH_INFO"], env["REQUEST_METHOD"]
    validate_route_and_method(path, method)
    data = parse_request_data(env, method, portal.origin)

    if path == SIGNIN_ROUTE:
        code = validate_signin_data(data)
        enforce_exact_origin(env, portal.origin)
        key, _session = portal.redeem(code)
        headers.append(("Set-Cookie", format_session_cookie(key)))
        return 200, render_signed_in()

    key, session = portal.resolve_session(env)
    if not session:
        if path != "/":
            raise Reject(401)
        ensure_no_parameters(data)
        return 200, render_signin_prompt()

    user = session.actor
    if path in WRITE_ROUTES:
        submitted = data.pop("csrf", "")
        if not verify_csrf_token(submitted, session.token):
            audit_service.record_csrf_denial(portal.database, user)
            raise Reject(403)

    if path == "/logout":
        ensure_no_parameters(data)
        portal.revoke_session(key)
        headers.append(("Set-Cookie", format_expired_cookie()))
        return 200, render_signed_out()

    if path == "/":
        ensure_no_parameters(data)
        orders = order_service.home_orders(portal.database, user, session.role)
        return 200, render_home(user, session, orders)

    if path == "/search":
        term = validate_search_data(data)
        rows = order_service.search_orders(portal.database, user, term)
        return 200, render_search_results(rows)

    if path == "/order":
        oid = validate_order_query_data(data)
        row = order_service.get_order_detail(portal.database, user, session.role, oid)
        return (200, view(row, session)) if row else (404, "")

    if path == "/request":
        oid, reason = validate_return_request_data(data)
        status = return_service.submit_return_request(
            portal.database, user, session.role, oid, reason
        )
        return status, render_recorded() if status == 201 else ""

    oid = validate_approval_data(data)
    status = credit_service.approve_credit(portal.database, user, session.role, oid)
    return status, render_recorded() if status == 201 else ""

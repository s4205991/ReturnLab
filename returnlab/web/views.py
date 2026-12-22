"""HTML views."""

from html import escape
from http import HTTPStatus
from pathlib import Path

from returnlab.config import CUSTOMER_NAMES
from returnlab.security.authorization import is_customer, is_reviewer
from returnlab.security.session import Session

STYLES_DIR = Path(__file__).resolve().parent / "styles"
MAIN_STYLESHEET = STYLES_DIR / "main.css"


def load_styles() -> str:
    """Read the stylesheet."""
    return MAIN_STYLESHEET.read_text(encoding="utf-8")


def form(
    path: str,
    session: Session,
    inputs: str,
    label: str,
    *,
    css_class: str = "card-form",
) -> str:
    """Build a form with a CSRF token."""
    token = escape(session.token, quote=True)
    class_attr = f' class="{escape(css_class, quote=True)}"' if css_class else ""
    return (
        f'<form method="post" action="{escape(path, quote=True)}"{class_attr}>'
        f'<input type="hidden" name="csrf" value="{token}">'
        f"{inputs}<button>{escape(label)}</button></form>"
    )


def view(row, session: Session) -> str:
    """Escape product and return text for HTML."""
    oid = row["id"]
    state = escape(row["state"], quote=True)
    page = (
        f"<h1>Order {oid}</h1>"
        f'<p class="order-field" data-label="Product">{escape(row["product"])}</p>'
        f'<p class="order-field" data-label="Amount paid">{row["paid"]:,} VND</p>'
        f'<p class="order-meta" data-state="{state}">Status: {state}</p>'
    )
    if row["reason"] or row["state"] != "paid":
        page += '<p id="reason">' + escape(row["reason"], quote=True) + "</p>"
    ident = f'<input type="hidden" name="id" value="{oid}">'
    if row["state"] == "paid" and is_customer(session.role):
        page += form(
            "/request",
            session,
            ident
            + '<label>Return reason <textarea required maxlength="240" name="reason" '
            'placeholder="Describe why you are returning this item (max 240 characters)...">'
            "</textarea></label> ",
            "Request return",
        )
    if row["state"] == "pending" and is_reviewer(session.role):
        page += form("/approve", session, ident, "Issue one local credit")
    return page


def render_signin_prompt() -> str:
    return (
        "<h1>Sign in to the local lab</h1>"
        '<p class="lead">Enter an operator-issued one-use code to inspect orders or review returns.</p>'
        '<form action="/signin" method="post" class="card-form">'
        '<label>One-use code <input type="password" name="code" required '
        'autocomplete="off" placeholder="Paste your temporary access code..."></label> '
        "<button>Sign in</button></form>"
    )


def render_signed_in() -> str:
    return (
        "<h1>Signed in</h1>"
        '<p class="lead">Your session is active. Continue to your dashboard to inspect orders.</p>'
    )


def render_signed_out() -> str:
    return (
        "<h1>Signed out</h1>"
        '<p class="lead">Your local session token has been revoked.</p>'
    )


def render_recorded() -> str:
    return (
        "<h1>Recorded</h1>"
        '<p class="lead">The return update and audit entry were committed atomically.</p>'
    )


def order_link(row, *, for_review: bool) -> str:
    summary = f'#{row["id"]} {escape(row["product"])}'
    badge = ""
    if for_review:
        name = CUSTOMER_NAMES.get(row["owner"], row["owner"])
        summary += f'<span class="order-customer">Customer: {escape(name)}</span>'
    else:
        state = escape(row["state"], quote=True)
        badge = f'<span class="order-state" data-state="{state}">{state.capitalize()}</span>'
    return (
        f'<li><a href="/order?id={row["id"]}">'
        f'<span>{summary}</span>'
        f'<span class="order-amount">{row["paid"]:,} VND</span>'
        f'{badge}</a></li>'
    )


def render_home(user: str, session: Session, orders=()) -> str:
    role = escape(session.role, quote=True)
    customer = is_customer(session.role)
    if customer:
        title = f"Orders for {escape(user)}"
        hint = "Select an order to see its details or request a return."
        empty = "You have no orders yet."
        list_class = "customer-orders"
    else:
        title = "Pending returns"
        hint = "Select an order to review the return reason before approving it."
        empty = "No returns are waiting for review."
        list_class = "pending-orders"

    page = (
        f'<p class="role-badge" data-role="{role}">Role: {role}</p>'
        f'<h1>{title} <span class="order-count">{len(orders)}</span></h1>'
        f'<p class="lead">{hint if orders else empty}</p>'
    )
    if orders:
        links = "".join(order_link(row, for_review=is_reviewer(session.role)) for row in orders)
        page += f'<ul class="order-list {list_class}">{links}</ul>'

    page += (
        '<form action="/order" class="inline-form secondary-form">'
        '<label>Order ID <input name="id" required placeholder="Enter order ID"></label> '
        "<button>View</button></form>"
    )
    if customer:
        page += (
            '<form action="/search" class="inline-form secondary-form">'
            '<label>Product keyword <input name="q" placeholder="Search product name..."></label> '
            "<button>Search my orders</button></form>"
        )
    return page + form("/logout", session, "", "Sign out", css_class="logout-form")


def render_search_results(rows) -> str:
    links = "".join(
        f'<li><a href="/order?id={r[0]}">#{r[0]} {escape(r[1])}</a></li>'
        for r in rows
    )
    empty_msg = (
        '<p class="lead">No matching purchases were found for this account.</p>'
        if not rows
        else ""
    )
    return f"<h1>{len(rows)} matches</h1>{empty_msg}<ul>{links}</ul>"


def render_status_heading(status: int) -> str:
    return f"<h1>{status} {HTTPStatus(status).phrase}</h1>"


def render_document(inner_html: str) -> bytes:
    """Wrap the page in the shared layout."""
    css = load_styles()
    return (
        '<!doctype html><html lang="en">'
        '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>ReturnLab</title>"
        f"<style>{css}</style>"
        "<header>RETURNLAB</header><main>"
        f'{inner_html}<p class="nav-home"><a href="/">Home</a></p></main></html>'
    ).encode("utf-8")

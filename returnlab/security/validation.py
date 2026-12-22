"""Request field checks."""

import re
from urllib.parse import parse_qsl

from returnlab.config import (
    MAX_BODY,
    MAX_FORM_FIELDS,
    MAX_REASON_LENGTH,
    MAX_SEARCH_LENGTH,
)
from returnlab.exceptions import Reject

_ORDER_ID_PATTERN = re.compile(r"[1-9][0-9]{0,8}")


def has_control_chars(text: str) -> bool:
    """Flag controls except tabs and line breaks."""
    return any((ord(ch) < 32 and ch not in "\t\n\r") or ord(ch) == 127 for ch in text)


def parse_fields(raw: str) -> dict[str, str]:
    """Parse form fields and reject duplicate names."""
    if len(raw) > MAX_BODY:
        raise Reject(413)
    try:
        pairs = parse_qsl(
            raw,
            keep_blank_values=True,
            strict_parsing=True,
            max_num_fields=MAX_FORM_FIELDS,
            errors="strict",
        )
    except (UnicodeError, ValueError):
        raise Reject(400)
    result = dict(pairs)
    if len(result) != len(pairs):
        raise Reject(400)
    return result


def parse_order_id(value: str) -> int:
    """Require 1 to 9 digits with no leading zero."""
    if not _ORDER_ID_PATTERN.fullmatch(value):
        raise Reject(400)
    return int(value)


def ensure_no_parameters(data: dict) -> None:
    """Reject extra parameters."""
    if data:
        raise Reject(400)


def validate_signin_data(data: dict) -> str:
    """Require a single sign-in code."""
    if set(data) != {"code"}:
        raise Reject(403)
    return data["code"].strip()


def validate_search_data(data: dict) -> str:
    """Check the search term."""
    if set(data) != {"q"} or len(data["q"]) > MAX_SEARCH_LENGTH or has_control_chars(data["q"]):
        raise Reject(400)
    return data["q"]


def validate_order_query_data(data: dict) -> int:
    """Check the lookup ID."""
    if set(data) != {"id"}:
        raise Reject(400)
    return parse_order_id(data["id"])


def validate_return_request_data(data: dict) -> tuple[int, str]:
    """Check the order ID and return reason."""
    if set(data) != {"id", "reason"}:
        raise Reject(400)
    oid = parse_order_id(data["id"])
    reason = data["reason"]
    if not reason.strip() or len(reason) > MAX_REASON_LENGTH or has_control_chars(reason):
        raise Reject(400)
    return oid, reason


def validate_approval_data(data: dict) -> int:
    """Accept only the order ID for approval."""
    if set(data) != {"id"}:
        raise Reject(400)
    return parse_order_id(data["id"])

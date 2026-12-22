"""Role checks for pages and actions."""

from returnlab.config import DEFAULT_ROLES, VALID_ROLES


def validate_role_map(roles: dict[str, str] | None) -> dict[str, str]:
    """Copy roles and reject unknown values."""
    resolved = dict(roles) if roles is not None else dict(DEFAULT_ROLES)
    if any(role not in VALID_ROLES for role in resolved.values()):
        raise ValueError("unknown role")
    return resolved


def is_customer(role: str) -> bool:
    return role == "customer"


def is_reviewer(role: str) -> bool:
    return role == "reviewer"


def can_request_return(role: str) -> bool:
    return role == "customer"


def can_approve_credit(role: str) -> bool:
    return role == "reviewer"

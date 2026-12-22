"""Simulate payments offline."""

from importlib import import_module

from . import provider, reconciliation
from .provider import accept
from .reconciliation import ReviewRequired, check_ledger, recover

__all__ = [
    "ReviewRequired",
    "accept",
    "check_ledger",
    "counts",
    "deliver",
    "exercise",
    "initialise",
    "provider",
    "reconciliation",
    "recover",
    "settlement",
]


def __getattr__(name):
    # Load the CLI once, even with python -m.
    if name == "settlement":
        return import_module(".settlement", __name__)
    if name in {"counts", "deliver", "exercise", "initialise"}:
        return getattr(import_module(".settlement", __name__), name)
    raise AttributeError(name)

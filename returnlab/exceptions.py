"""Application errors."""


class Reject(Exception):
    """Reject a request with an HTTP status."""

    def __init__(self, code: int):
        super().__init__(code)
        self.code = code


class ReviewRequired(Exception):
    """A reviewer must check the payment."""

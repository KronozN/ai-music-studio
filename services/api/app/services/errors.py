class Conflict(Exception):
    """A request that is valid but not allowed in the current state (HTTP 409)."""

    def __init__(self, message: str, blockers: list[str] | None = None):
        super().__init__(message)
        self.message = message
        self.blockers = blockers or []


class PermissionDenied(Exception):
    """The caller is known but a business rule forbids this action (HTTP 403)."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class Unavailable(Exception):
    """A dependency we need, such as file storage, is not working right now (HTTP 503)."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message

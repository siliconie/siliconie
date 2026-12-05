"""Rules the domain refuses on. The application turns them into the kernel's errors."""


class Rejected(ValueError):
    """A value broke a rule: ``field`` names what was wrong, ``code`` says how."""

    def __init__(self, field: str, code: str) -> None:
        super().__init__(f"{field}: {code}")
        self.field = field
        self.code = code


class Blocked(Exception):
    """The request is well formed, but the state of things does not allow it now: ``code`` says why."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message

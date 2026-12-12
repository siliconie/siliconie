"""Rules the domain refuses on. The application turns them into the kernel's errors."""


class Rejected(ValueError):
    """A value broke a rule: ``field`` names what was wrong, ``code`` says how."""

    def __init__(self, field: str, code: str) -> None:
        super().__init__(f"{field}: {code}")
        self.field = field
        self.code = code


class Refused(Exception):
    """What was asked cannot happen now, as ``code`` says, such as a request that is no longer open."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code

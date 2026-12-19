"""Rules the domain refuses on. The application turns them into the kernel's errors."""


class Rejected(ValueError):
    """A value broke a rule: ``field`` names what was wrong, ``code`` says how."""

    def __init__(self, field: str, code: str) -> None:
        super().__init__(f"{field}: {code}")
        self.field = field
        self.code = code


class Refused(Exception):
    """Something cannot be done now: ``code`` says why, ``lines`` the numbers of the lines it is about."""

    def __init__(self, code: str, lines: list[str] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.lines = lines or []

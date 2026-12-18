"""Analytics' refusals, raised by the domain and turned into the kernel's errors by the application."""


class Rejected(Exception):
    """One field is wrong: ``field`` and a message ``code``."""

    def __init__(self, field: str, code: str) -> None:
        super().__init__(f"{field}: {code}")
        self.field, self.code = field, code


class Refused(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code

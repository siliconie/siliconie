"""Rules the domain refuses on. The application turns them into the kernel's errors."""


class Rejected(ValueError):
    """Values broke rules: ``fields`` maps each field to a code saying how. A form's definition is checked as a
    whole, so one refusal can name every question that is wrong (fields such as ``questions.q1``)."""

    def __init__(self, field: str = "", code: str = "", *, fields: dict[str, str] | None = None) -> None:
        self.fields = dict(fields or {})
        if field:
            self.fields[field] = code
        super().__init__(", ".join(f"{k}: {v}" for k, v in self.fields.items()))


class Blocked(Exception):
    """The request is well formed, but the state of things does not allow it now: ``code`` says why."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message

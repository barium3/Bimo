"""Stable public errors for Python, the command line and the local HTTP API."""


class BimoError(ValueError):
    """An optional unit is one-based and counts an entire formula once."""

    default_code = "invalid_request"

    def __init__(self, message, *, code=None, unit=None, token=None):
        self.code = code or self.default_code
        self.message = message
        self.unit = unit
        self.token = token
        prefix = f"第 {unit} 个单元 {token} " if unit is not None else ""
        super().__init__(prefix + message)

    def at(self, unit, token):
        return type(self)(self.message, code=self.code, unit=unit, token=token)

    def as_dict(self):
        return {"error": str(self), "code": self.code, "unit": self.unit, "input": self.token}


class StyleError(BimoError):
    default_code = "invalid_style"


class ResourceError(BimoError):
    """Local resource missing, damaged or incompatible."""

    default_code = "resource_error"

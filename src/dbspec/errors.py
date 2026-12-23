"""DBSpec exception types."""

from collections.abc import Iterable
from operator import attrgetter

from dbspec.diagnostics import (
    DatabaseLoadDiagnostic,
    FileDiagnostic,
    ModelDiagnostic,
    _as_sorted_typed_tuple,
    _as_typed_tuple,
)


class DBSpecError(Exception):
    """Base class for all DBSpec exceptions."""


class DBSpecFileError(DBSpecError):
    """Raised when a DBSpec file cannot be processed."""

    def __init__(
        self, errors: str | FileDiagnostic | Iterable[FileDiagnostic]
    ) -> None:
        """Accept either a single message or file-error diagnostics."""
        if isinstance(errors, str):
            errors = FileDiagnostic(errors)

        self.errors = _as_sorted_typed_tuple(errors, FileDiagnostic, "errors")
        super().__init__("\n".join(map(str, self.errors)))


class DBSpecLoadError(DBSpecError):
    """Raised when a DBSpec file or directory cannot be loaded."""

    def __init__(
        self,
        errors: str
        | DatabaseLoadDiagnostic
        | Iterable[DatabaseLoadDiagnostic],
    ) -> None:
        """Accept either a single message or load-error diagnostics."""
        if isinstance(errors, str):
            self.errors = ()
            msg = errors
        else:
            self.errors = _as_sorted_typed_tuple(
                errors, DatabaseLoadDiagnostic, "errors"
            )
            msg = "\n\n".join(map(str, self.errors))

        super().__init__(msg)

    @property
    def count(self) -> int:
        """Return the number of errors represented."""
        return sum(map(attrgetter("count"), self.errors)) if self.errors else 1


class DBSpecModelError(DBSpecError):
    """Raised when a DBSpec model fails validation."""

    def __init__(
        self, errors: str | ModelDiagnostic | Iterable[ModelDiagnostic]
    ) -> None:
        """Accept either a single message or model-error diagnostics."""
        if isinstance(errors, str):
            self.errors = ()
            msg = errors
        else:
            self.errors = _as_typed_tuple(errors, ModelDiagnostic, "errors")
            msg = "\n".join(map(str, self.errors))

        super().__init__(msg)


class DBSpecParseError(DBSpecError):
    """Raised when the contents of a DBSpec file cannot be parsed."""

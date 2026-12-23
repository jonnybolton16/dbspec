"""DBSpec error diagnostics.

Error diagnostics include a message and optional source location(s)
information. Diagnostics can be file or database scoped.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from textwrap import indent
from typing import Protocol, Self

from dbspec.models import DBSpecModel


def _as_tuple[T](values: T | Iterable[T]) -> tuple[T, ...]:
    """Convert a value or iterable of values into a tuple."""
    return tuple(values) if isinstance(values, Iterable) else (values,)


def _as_int_tuple(numbers: int | Iterable[int]) -> tuple[int, ...]:
    """Convert a number or iterable of numbers into a sorted tuple.

    All numbers must be positive integers.

    Args:
      numbers: The number or iterable of numbers to be converted.

    Returns:
      A tuple containing the numbers, sorted in ascending order.

    Raises:
      ValueError: If any number is not a positive integer.
    """
    numbers = _as_tuple(numbers)

    # do not accept subclasses of int (i.e. bool) or non-positive values
    if any(type(number) is not int or number < 1 for number in numbers):
        msg = "Line numbers must be positive integers"
        raise ValueError(msg)

    return tuple(sorted(numbers))


def _as_typed_tuple[T](
    values: T | Iterable[T], value_type: type[T], value_name: str
) -> tuple[T, ...]:
    """Convert a value or iterable of values into a type-checked tuple.

    Args:
      values: The value or iterable of values to be converted.
      value_type: The expected type of each value.
      value_name: A human-readable name for the tuple, used in error
        messages.

    Returns:
      A tuple containing the values.

    Raises:
      TypeError: If any value is not of the specified type.
    """
    values = _as_tuple(values)

    if not all(isinstance(val, value_type) for val in values):
        msg = f"All {value_name} must be instances of {value_type.__name__!r}"
        raise TypeError(msg)

    return tuple(values)


def _as_sorted_typed_tuple[T: Sortable](
    values: T | Iterable[T], value_type: type[T], value_name: str
) -> tuple[T, ...]:
    """Convert a value or iterable of values into a sorted tuple.

    The specified type must be sortable (i.e. implements the `__lt__`
    method).

    Args:
      values: The value or iterable of values to be converted.
      value_type: The expected type of each value.
      value_name: A human-readable name for the tuple, used in error
        messages.

    Returns:
      A tuple containing the values, sorted in ascending order.

    Raises:
      TypeError: If any value is not of the specified type.
    """
    return tuple(sorted(_as_typed_tuple(values, value_type, value_name)))


class Sortable(Protocol):
    """Protocol for sortable objects."""

    def __lt__(self, other: Self) -> bool: ...  # noqa: D105


@dataclass(frozen=True)
class ModelDiagnostic:
    """A model-scoped error diagnostic.

    Intended for model-scoped, database-level validation diagnostics.
    Callers should map the DBSpec model objects to the corresponding
    file locations.
    """

    message: str
    objects: tuple[DBSpecModel, ...]

    def __post_init__(self) -> None:
        """Normalize objects."""
        object.__setattr__(
            self,
            "objects",
            _as_typed_tuple(self.objects, DBSpecModel, "objects"),
        )

    def __str__(self) -> str:
        """Format the diagnostic, alongside its model objects."""
        objects = "\n".join(map(str, self.objects))
        return f"{self.message}:\n{indent(objects, '  ')}"


@dataclass(order=True, frozen=True)
class FileDiagnostic:
    """A file-scoped error diagnostic.

    An empty `line_numbers` indicates that the diagnostic applies to the
    file as a whole.
    """

    line_numbers: tuple[int, ...] = field(default=(), kw_only=True)
    message: str

    def __post_init__(self) -> None:
        """Normalize line numbers."""
        object.__setattr__(
            self, "line_numbers", _as_int_tuple(self.line_numbers)
        )

    def __str__(self) -> str:
        """Format the diagnostic, with line numbers if applicable."""
        if not self.line_numbers:
            return self.message

        numbers = ", ".join(map(str, self.line_numbers))
        label = "line" if len(self.line_numbers) == 1 else "lines"
        return f"{label} {numbers} - {self.message} ??? happy with format ???"


@dataclass(order=True, frozen=True)
class FileLocation:
    """A location within a DBSpec file.

    An empty `line_numbers` indicates that the location refers to the
    file as a whole.
    """

    path: Path
    line_numbers: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        """Normalize line numbers."""
        object.__setattr__(
            self, "line_numbers", _as_int_tuple(self.line_numbers)
        )

    def __str__(self) -> str:
        """Format the file location, with line numbers if applicable."""
        if not self.line_numbers:
            return str(self.path)

        numbers = ", ".join(map(str, self.line_numbers))
        label = "line" if len(self.line_numbers) == 1 else "lines"
        return f"{self.path} ({label} {numbers}) ??? happy with format ???"


class DatabaseLoadDiagnostic(ABC):
    """Base class for database-scoped load-error diagnostics."""

    @abstractmethod
    def __str__(self) -> str: ...  # noqa: D105

    def __lt__(self, other: object) -> bool:
        """Compare diagnostics for ordering.

        Instances of `DBFileDiagnostic` are ordered before instances of
        `DBModelDiagnostic`. When both instances are of the same type,
        delegate to that type's `_lt_same_type` method.
        """
        if not isinstance(other, DatabaseLoadDiagnostic):
            return NotImplemented

        if type(self) is not type(other):
            return isinstance(self, DBFileDiagnostic)

        return self._lt_same_type(other)

    @abstractmethod
    def _lt_same_type(self, other: Self) -> bool: ...

    @property
    @abstractmethod
    def count(self) -> int: ...  # noqa: D102


@dataclass(frozen=True)
class DBFileDiagnostic(DatabaseLoadDiagnostic):
    """A database-scoped collection of diagnostics for a single file."""

    path: Path
    diagnostics: tuple[FileDiagnostic, ...]

    def __post_init__(self) -> None:
        """Normalize diagnostics."""
        object.__setattr__(
            self,
            "diagnostics",
            _as_sorted_typed_tuple(
                self.diagnostics, FileDiagnostic, "diagnostics"
            ),
        )

    def __str__(self) -> str:
        """Format the collection, alongside its path."""
        diagnostics = "\n".join(map(str, self.diagnostics))
        return f"{self.path}:\n{indent(diagnostics, '  ')}"

    def _lt_same_type(self, other: Self) -> bool:
        """Compare diagnostics by file path."""
        return self.path < other.path

    @property
    def count(self) -> int:
        """Return the number of error diagnostics represented."""
        return len(self.diagnostics)


@dataclass(frozen=True)
class DBModelDiagnostic(DatabaseLoadDiagnostic):
    """A database-scoped error diagnostic involving multiple files."""

    message: str
    locations: tuple[FileLocation, ...]

    def __post_init__(self) -> None:
        """Normalize locations."""
        object.__setattr__(
            self,
            "locations",
            _as_sorted_typed_tuple(self.locations, FileLocation, "locations"),
        )

    def __str__(self) -> str:
        """Format the diagnostic, alongside its file locations."""
        locations = "\n".join(map(str, self.locations))
        return f"{self.message}:\n{indent(locations, '  ')}"

    def _lt_same_type(self, other: Self) -> bool:
        """Compare diagnostics by file locations."""
        return self.locations < other.locations

    @property
    def count(self) -> int:
        """Return the number of error diagnostics represented."""
        return 1

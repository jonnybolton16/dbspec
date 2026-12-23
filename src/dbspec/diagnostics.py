"""DBSpec error diagnostics.

Error diagnostics include a message and optional source location(s)
information. Diagnostics can be file or database scoped.
"""

from collections.abc import Iterable
from dataclasses import dataclass


def _as_tuple[T](values: T | Iterable[T]) -> tuple[T, ...]:
    """Convert a value or iterable of values into a tuple."""
    return tuple(values) if isinstance(values, Iterable) else (values,)


def _as_int_tuple(numbers: int | Iterable[int]) -> tuple[int, ...]:
    """Convert a number or iterable of numbers into a tuple.

    All numbers must be positive integers.

    Args:
      numbers: The number or iterable of numbers to be converted.

    Returns:
      A tuple containing the numbers.

    Raises:
      ValueError: If any number is not a positive integer.
    """
    numbers = _as_tuple(numbers)

    # do not accept subclasses of int (i.e. bool) or non-positive values
    if any(type(number) is not int or number < 1 for number in numbers):
        msg = "Line numbers must be positive integers"
        raise ValueError(msg)

    return tuple(numbers)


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


@dataclass(frozen=True)
class FileDiagnostic:
    """A file-scoped error diagnostic.

    An empty `line_numbers` indicates that the diagnostic applies to the
    file as a whole.
    """

    message: str
    line_numbers: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        """Normalize line numbers."""
        object.__setattr__(
            self, "line_numbers", _as_int_tuple(self.line_numbers)
        )

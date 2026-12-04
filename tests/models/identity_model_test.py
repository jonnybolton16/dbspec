"""DBSpec identity model tests."""

import pytest

from dbspec.errors import DBSpecModelError
from dbspec.models import Identity
from tests.utils import parametrize_cases

# --------------
# Error messages
# --------------
MSG_INCREMENT_ZERO = "Identity increment cannot be zero"


# -------------------
# Identity validation
# -------------------
def test_valid_identity_default() -> None:
    """Accept the default identity definition."""
    Identity()


@parametrize_cases(
    ("seed", "increment"),
    ((5, 10), "non-default"),
    ((-2, 3), "negative-seed"),
    ((3, -2), "negative-increment"),
    ((0, 1), "zero-seed"),
)
def test_valid_identity(seed: int, increment: int) -> None:
    """Accept a valid identity definition."""
    Identity(seed=seed, increment=increment)


def test_invalid_zero_increment() -> None:
    """Reject an increment of zero."""
    with pytest.raises(DBSpecModelError, match=MSG_INCREMENT_ZERO):
        Identity(increment=0)

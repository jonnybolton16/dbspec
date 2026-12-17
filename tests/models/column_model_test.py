"""DBSpec column model tests."""

from re import escape

import pytest

from dbspec.errors import DBSpecModelError
from dbspec.models import Column, Identity
from tests.utils import (
    EMPTY_DECLARATIONS,
    INVALID_IDENTIFIERS,
    VALID_IDENTIFIERS,
    parametrize_cases,
)

# --------------
# Error messages
# --------------
MSG_NAME_INVALID = "Column name {name} is not a valid identifier"
MSG_DATATYPE_EMPTY = "Column datatype cannot be empty"
MSG_IDENTITY_NULLABLE = "Identity column cannot be nullable"
MSG_IDENTITY_DEFAULT = "Identity column cannot have a default value"
MSG_DEFAULT_EMPTY = "Column default value cannot be empty"


# --------------------------
# String-attribute stripping
# --------------------------
def test_string_attr_stripping() -> None:
    """Strip whitespace from string attributes."""
    # no default
    col = Column(name="  id  ", datatype="  INT  ", nullable=False)

    assert col.name == "id"
    assert col.datatype == "INT"
    assert col.default is None

    # with default
    col = Column(
        name="  name  ",
        datatype="  VARCHAR(50)  ",
        nullable=True,
        default="  'NOT SET'  ",
    )

    assert col.name == "name"
    assert col.datatype == "VARCHAR(50)"
    assert col.default == "'NOT SET'"


# ---------------
# Name validation
# ---------------
@parametrize_cases("name", *VALID_IDENTIFIERS)
def test_valid_column_name(name: str) -> None:
    """Accept a valid column identifier."""
    Column(name=name, datatype="INT", nullable=False)


@parametrize_cases("name", *INVALID_IDENTIFIERS, *EMPTY_DECLARATIONS)
def test_invalid_column_name(name: str) -> None:
    """Reject an invalid or empty column identifier."""
    with pytest.raises(
        DBSpecModelError,
        match=MSG_NAME_INVALID.format(name=escape(repr(name.strip()))),
    ):
        Column(name=name, datatype="INT", nullable=False)


# -------------------
# Datatype validation
# -------------------
@parametrize_cases("datatype", *EMPTY_DECLARATIONS)
def test_invalid_datatype(datatype: str) -> None:
    """Reject an empty or whitespace-only datatype."""
    with pytest.raises(DBSpecModelError, match=MSG_DATATYPE_EMPTY):
        Column(name="id", datatype=datatype, nullable=False)


# ----------------------------------------
# Identity and nullable/default validation
# ----------------------------------------
def test_valid_identity() -> None:
    """Accept a non-nullable identity column without a default."""
    Column(name="id", datatype="INT", nullable=False, identity=Identity())


def test_invalid_identity_nullable() -> None:
    """Reject a nullable identity column."""
    with pytest.raises(DBSpecModelError, match=MSG_IDENTITY_NULLABLE):
        Column(name="id", datatype="INT", nullable=True, identity=Identity())


def test_invalid_identity_default() -> None:
    """Reject an identity column with a default."""
    with pytest.raises(DBSpecModelError, match=MSG_IDENTITY_DEFAULT):
        Column(
            name="id",
            datatype="INT",
            nullable=False,
            identity=Identity(),
            default="1",
        )


# -------------------
# Default validation
# -------------------
@parametrize_cases("default", *EMPTY_DECLARATIONS)
def test_invalid_default(default: str) -> None:
    """Reject an empty or whitespace-only default value."""
    with pytest.raises(DBSpecModelError, match=MSG_DEFAULT_EMPTY):
        Column(name="id", datatype="INT", nullable=False, default=default)


# ---------------------
# String representation
# ---------------------
def test_column_string() -> None:
    """Format a column using its name."""
    column = Column(name="id", datatype="INT", nullable=False)

    assert str(column) == "id"

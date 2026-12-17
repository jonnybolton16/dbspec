"""DBSpec table-name model tests."""

from re import escape

import pytest

from dbspec.errors import DBSpecModelError
from dbspec.models import TableName
from tests.utils import (
    EMPTY_DECLARATIONS,
    INVALID_IDENTIFIERS,
    SCHEMA,
    TABLE_NAME,
    VALID_IDENTIFIERS,
    VALID_SCHEMA_TABLE,
    VALID_SCHEMA_TABLE_FORMAT,
    parametrize_cases,
)

# --------------
# Error messages
# --------------
MSG_SCHEMA_INVALID = "Schema {schema} is not a valid identifier"
MSG_NAME_INVALID = "Name {name} is not a valid identifier"


# --------------------------
# String-attribute stripping
# --------------------------
def test_string_attr_stripping() -> None:
    """Strip whitespace from string attributes."""
    identifier = TableName(schema=f"  {SCHEMA}  ", name=f"  {TABLE_NAME}  ")

    assert identifier.schema == SCHEMA
    assert identifier.name == TABLE_NAME


# ---------------
# Schema validation
# ---------------
@parametrize_cases("schema", *VALID_IDENTIFIERS)
def test_valid_schema(schema: str) -> None:
    """Accept a valid schema identifier."""
    TableName(schema=schema, name=TABLE_NAME)


@parametrize_cases("schema", *INVALID_IDENTIFIERS, *EMPTY_DECLARATIONS)
def test_invalid_schema(schema: str) -> None:
    """Reject an invalid or empty schema identifier."""
    with pytest.raises(
        DBSpecModelError,
        match=MSG_SCHEMA_INVALID.format(schema=escape(repr(schema.strip()))),
    ):
        TableName(schema=schema, name=TABLE_NAME)


# ---------------
# Name validation
# ---------------
@parametrize_cases("name", *VALID_IDENTIFIERS)
def test_valid_name(name: str) -> None:
    """Accept a valid name identifier."""
    TableName(schema=SCHEMA, name=name)


@parametrize_cases("name", *INVALID_IDENTIFIERS, *EMPTY_DECLARATIONS)
def test_invalid_name(name: str) -> None:
    """Reject an invalid or empty name identifier."""
    with pytest.raises(
        DBSpecModelError,
        match=MSG_NAME_INVALID.format(name=escape(repr(name.strip()))),
    ):
        TableName(schema=SCHEMA, name=name)


# ---------------------
# String representation
# ---------------------
def test_table_name_string() -> None:
    """Format a fully-qualified table name."""
    assert str(VALID_SCHEMA_TABLE) == VALID_SCHEMA_TABLE_FORMAT

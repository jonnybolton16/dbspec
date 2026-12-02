"""DBSpec database model tests."""

import pytest

from dbspec.errors import DBSpecModelError
from dbspec.models import Database, Table, TableName
from tests.utils import SCHEMA, TABLE_NAME, VALID_SCHEMA_TABLE, escaped_repr

# --------------
# Error messages
# --------------
MSG_TABLE_DUPLICATE = "Database already has a table named {table}"


# -------------
# Adding tables
# -------------
def test_valid_add_tables() -> None:
    """Add distinct tables, including with repeated schemas or names."""
    db = Database()
    tables = (
        Table(identifier=VALID_SCHEMA_TABLE),
        Table(identifier=TableName(SCHEMA, "orders")),
        Table(identifier=TableName("staging", TABLE_NAME)),
    )
    for table in tables:
        db.add_table(table)

    assert db.tables == {table.identifier: table for table in tables}


def test_invalid_add_duplicate_table() -> None:
    """Reject a second table with the same identifier."""
    db = Database()
    table = Table(identifier=VALID_SCHEMA_TABLE)
    db.add_table(table)

    with pytest.raises(
        DBSpecModelError,
        match=MSG_TABLE_DUPLICATE.format(
            table=escaped_repr(f"{SCHEMA}.{TABLE_NAME}")
        ),
    ):
        db.add_table(Table(identifier=TableName(SCHEMA, TABLE_NAME)))

    assert db.tables == {table.identifier: table}

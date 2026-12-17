"""DBSpec database model tests."""

from dataclasses import FrozenInstanceError
from re import escape

import pytest

from dbspec.errors import DBSpecModelError
from dbspec.models import Database, Table, TableName
from tests.utils import SCHEMA, TABLE_NAME, VALID_SCHEMA_TABLE

# --------------
# Error messages
# --------------
MSG_TABLE_DUPLICATE = "Database already has a table named {table}"


# ---------------------
# Read-only collections
# ---------------------
def test_tables_read_only_live_view() -> None:
    """Expose tables as a read-only live view."""
    db = Database()
    table = Table(identifier=VALID_SCHEMA_TABLE)

    tables = db.tables
    assert tables == {}

    # block adding to the view directly
    # check the tables are unchanged
    with pytest.raises(TypeError):
        tables[table.identifier] = table
    assert db.tables == {}

    # block setting the tables directly
    # check the tables are unchanged
    with pytest.raises(FrozenInstanceError):
        db.tables = {table.identifier: table}
    assert db.tables == {}

    # allow adding via the database's method
    # check the live view is updated
    db.add_table(table)
    assert tables == {table.identifier: table}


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
            table=escape(repr(f"{SCHEMA}.{TABLE_NAME}"))
        ),
    ):
        db.add_table(Table(identifier=TableName(SCHEMA, TABLE_NAME)))

    assert db.tables == {table.identifier: table}

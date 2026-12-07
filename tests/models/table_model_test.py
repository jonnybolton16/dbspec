"""DBSpec table model tests."""

from dataclasses import FrozenInstanceError

import pytest

from dbspec.errors import DBSpecModelError
from dbspec.models import (
    Column,
    ForeignKey,
    Identity,
    Key,
    PrimaryKey,
    ReferentialAction,
    Table,
    UniqueKey,
)
from tests.utils import (
    VALID_SCHEMA_TABLE,
    VALID_SCHEMA_TABLE_FORMAT,
    escaped_repr,
    parametrize_cases,
)

identity_column = Column(
    name="id", datatype="INT", nullable=False, identity=Identity()
)
nullable_column = Column(name="name", datatype="VARCHAR(100)", nullable=True)
default_column = Column(
    name="dt", datatype="DATETIME2", nullable=False, default="SYSDATETIME()"
)


# --------------
# Error messages
# --------------
MSG_COLUMN_DUPLICATE = "Table already has a column named {name}"
MSG_IDENTITY_SECOND = "Table already has an identity column"
MSG_COLUMNS_BEFORE_KEY = (
    "Cannot add a key to a table with no columns; add columns first"
)
MSG_KEY_UNSUPPORTED = "Unsupported key type: {key_type}"
MSG_KEY_COLUMNS_MISSING = (
    "{key_type} columns {columns} do not exist in the table"
)
MSG_PK_SECOND = "Table already has a primary key"
MSG_PK_NULLABLE = "PrimaryKey cannot have nullable columns"
MSG_FK_SET_DEFAULT = (
    "ForeignKey can only use SET DEFAULT when each "
    "of its columns has a default or is nullable"
)
MSG_FK_SET_NULL = (
    "ForeignKey can only use SET NULL when each of its columns is nullable"
)


# ---------------------
# Read-only collections
# ---------------------
def test_columns_read_only_live_view() -> None:
    """Expose columns as a read-only live view."""
    table = Table(identifier=VALID_SCHEMA_TABLE)

    columns = table.columns
    assert columns == {}

    # block adding to the view directly
    # check the columns are unchanged
    with pytest.raises(TypeError):
        columns[identity_column.name] = identity_column
    assert table.columns == {}

    # block setting the columns directly
    # check the columns are unchanged
    with pytest.raises(FrozenInstanceError):
        table.columns = {identity_column.name: identity_column}
    assert table.columns == {}

    # allow adding via the table's method
    # check the live view is updated
    table.add_column(identity_column)
    assert columns == {identity_column.name: identity_column}


def test_primary_key_read_only() -> None:
    """Block direct updates to the primary key."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    table.add_column(identity_column)
    key = PrimaryKey(columns=(identity_column.name,))

    primary_key = table.primary_key
    assert primary_key is None

    # block setting the primary key directly
    # check the primary key is unchanged
    with pytest.raises(FrozenInstanceError):
        table.primary_key = key
    assert table.primary_key is None

    # allow adding via the table's method
    table.add_key(key)
    assert table.primary_key == key


@parametrize_cases(
    ("key_type", "collection"),
    ((UniqueKey, "unique_keys"), "uq"),
    ((ForeignKey, "foreign_keys"), "fk"),
)
def test_keys_read_only_snapshot(key_type: type[Key], collection: str) -> None:
    """Expose keys as a read-only snapshot."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    table.add_column(identity_column)
    if key_type is ForeignKey:
        key = key_type(
            columns=(identity_column.name,),
            referenced_table=VALID_SCHEMA_TABLE,
            referenced_columns=(identity_column.name,),
        )
    else:
        key = key_type(columns=(identity_column.name,))

    keys = getattr(table, collection)
    assert keys == ()

    # allow adding to the snapshot directly
    # check the keys are unchanged
    modified_keys = keys + (key,)  # noqa: RUF005
    assert modified_keys == (key,)
    assert getattr(table, collection) == ()

    # block setting the keys directly
    # check the keys are unchanged
    with pytest.raises(FrozenInstanceError):
        setattr(table, collection, (key,))
    assert getattr(table, collection) == ()

    # allow adding via the table's method,
    # check the snapshot is unchanged
    table.add_key(key)
    assert keys == ()
    assert getattr(table, collection) == (key,)


# ---------------------
# String representation
# ---------------------
def test_table_string() -> None:
    """Format a table using its fully-qualified identifier."""
    table = Table(identifier=VALID_SCHEMA_TABLE)

    assert str(table) == VALID_SCHEMA_TABLE_FORMAT


# --------------
# Adding columns
# --------------
def test_valid_add_columns() -> None:
    """Add distinct columns, including one identity column."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    columns = (identity_column, nullable_column)
    for column in columns:
        table.add_column(column)

    assert table.columns == {column.name: column for column in columns}


def test_invalid_add_duplicate_column() -> None:
    """Reject a second column with the same name."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    table.add_column(nullable_column)

    with pytest.raises(
        DBSpecModelError,
        match=MSG_COLUMN_DUPLICATE.format(
            name=escaped_repr(nullable_column.name)
        ),
    ):
        table.add_column(
            Column(
                name=nullable_column.name, datatype="VARCHAR", nullable=True
            )
        )

    assert table.columns == {nullable_column.name: nullable_column}


def test_invalid_add_second_identity_column() -> None:
    """Reject a second identity column."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    table.add_column(identity_column)

    with pytest.raises(DBSpecModelError, match=MSG_IDENTITY_SECOND):
        table.add_column(
            Column(
                name="other_id",
                datatype="INT",
                nullable=False,
                identity=Identity(),
            )
        )

    assert table.columns == {identity_column.name: identity_column}


# ---------------------
# Adding keys (general)
# ---------------------
def test_invalid_add_key_without_columns() -> None:
    """Reject a key when the table has no columns."""
    table = Table(identifier=VALID_SCHEMA_TABLE)

    with pytest.raises(DBSpecModelError, match=MSG_COLUMNS_BEFORE_KEY):
        table.add_key(PrimaryKey(columns=(identity_column.name,)))


def test_invalid_key_type() -> None:
    """Reject an unsupported key type."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    table.add_column(identity_column)

    with pytest.raises(
        DBSpecModelError, match=MSG_KEY_UNSUPPORTED.format(key_type="Key")
    ):
        table.add_key(Key(columns=(identity_column.name,)))


@parametrize_cases(
    "key_type",
    (PrimaryKey, "pk"),
    (UniqueKey, "uq"),
    (ForeignKey, "fk"),
)  # fmt: skip
def test_invalid_key_missing_column(key_type: type[Key]) -> None:
    """Reject keys containing a column not present in the table."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    table.add_column(identity_column)

    columns = ("missing1", "missing2")
    if key_type is ForeignKey:
        key = key_type(
            columns=columns,
            referenced_table=VALID_SCHEMA_TABLE,
            referenced_columns=columns,
        )
    else:
        key = key_type(columns=columns)

    with pytest.raises(
        DBSpecModelError,
        match=MSG_KEY_COLUMNS_MISSING.format(
            key_type=key_type.__name__, columns="'missing1', 'missing2'"
        ),
    ):
        table.add_key(key)


# -------------------
# Adding primary keys
# -------------------
def test_valid_primary_key() -> None:
    """Add a primary key with non-nullable columns."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    table.add_column(identity_column)
    key = PrimaryKey(columns=(identity_column.name,))
    table.add_key(key)

    assert table.primary_key == key


def test_invalid_second_primary_key() -> None:
    """Reject a second primary key."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    for column in (identity_column, nullable_column):
        table.add_column(column)
    key = PrimaryKey(columns=(identity_column.name,))
    table.add_key(key)

    with pytest.raises(DBSpecModelError, match=MSG_PK_SECOND):
        table.add_key(PrimaryKey(columns=(nullable_column.name,)))

    assert table.primary_key == key


def test_invalid_primary_key_nullable_column() -> None:
    """Reject a primary key containing a nullable column."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    for column in (identity_column, nullable_column):
        table.add_column(column)

    with pytest.raises(DBSpecModelError, match=MSG_PK_NULLABLE):
        table.add_key(
            PrimaryKey(columns=(identity_column.name, nullable_column.name))
        )

    assert table.primary_key is None


# ------------------
# Adding unique keys
# ------------------
def test_valid_multiple_unique_keys() -> None:
    """Add multiple unique keys, including one on a nullable column."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    columns = (identity_column, nullable_column)
    for column in columns:
        table.add_column(column)
    keys = tuple(UniqueKey(columns=(column.name,)) for column in columns)
    for key in keys:
        table.add_key(key)

    assert table.unique_keys == keys


# -------------------
# Adding foreign keys
# -------------------
@parametrize_cases(
    ("on_delete", "on_update"),
    ((ReferentialAction.SET_DEFAULT, ReferentialAction.NO_ACTION), "delete"),
    ((ReferentialAction.NO_ACTION, ReferentialAction.SET_DEFAULT), "update"),
)
@parametrize_cases(
    "columns",
    ((nullable_column,), "nullable"),
    ((default_column,), "default"),
    ((nullable_column, default_column), "mixed"),
)
def test_valid_foreign_key_set_default(
    on_delete: ReferentialAction,
    on_update: ReferentialAction,
    columns: tuple[Column, ...],
) -> None:
    """Accept SET DEFAULT when all columns have defaults/are nullable."""  # noqa: W505
    table = Table(identifier=VALID_SCHEMA_TABLE)
    for column in columns:
        table.add_column(column)
    column_names = tuple(column.name for column in columns)
    key = ForeignKey(
        columns=column_names,
        referenced_table=VALID_SCHEMA_TABLE,
        referenced_columns=column_names,
        on_delete=on_delete,
        on_update=on_update,
    )
    table.add_key(key)

    assert table.foreign_keys == (key,)


@parametrize_cases(
    ("on_delete", "on_update"),
    ((ReferentialAction.SET_DEFAULT, ReferentialAction.NO_ACTION), "delete"),
    ((ReferentialAction.NO_ACTION, ReferentialAction.SET_DEFAULT), "update"),
)
@parametrize_cases(
    "valid_columns",
    ((), "no-valid"),
    ((nullable_column, default_column), "some-valid"),
)
def test_invalid_foreign_key_set_default(
    on_delete: ReferentialAction,
    on_update: ReferentialAction,
    valid_columns: tuple[Column, ...],
) -> None:
    """Reject SET DEFAULT when a column has no default/is not nullable."""  # noqa: W505
    table = Table(identifier=VALID_SCHEMA_TABLE)
    columns = (*valid_columns, identity_column)
    for column in columns:
        table.add_column(column)
    column_names = tuple(column.name for column in columns)
    key = ForeignKey(
        columns=column_names,
        referenced_table=VALID_SCHEMA_TABLE,
        referenced_columns=column_names,
        on_delete=on_delete,
        on_update=on_update,
    )

    with pytest.raises(DBSpecModelError, match=MSG_FK_SET_DEFAULT):
        table.add_key(key)

    assert table.foreign_keys == ()


@parametrize_cases(
    ("on_delete", "on_update"),
    ((ReferentialAction.SET_NULL, ReferentialAction.NO_ACTION), "delete"),
    ((ReferentialAction.NO_ACTION, ReferentialAction.SET_NULL), "update"),
)
def test_valid_foreign_key_set_null(
    on_delete: ReferentialAction, on_update: ReferentialAction
) -> None:
    """Accept SET NULL when all columns are nullable."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    table.add_column(nullable_column)
    key = ForeignKey(
        columns=(nullable_column.name,),
        referenced_table=VALID_SCHEMA_TABLE,
        referenced_columns=(nullable_column.name,),
        on_delete=on_delete,
        on_update=on_update,
    )
    table.add_key(key)

    assert table.foreign_keys == (key,)


@parametrize_cases(
    ("on_delete", "on_update"),
    ((ReferentialAction.SET_NULL, ReferentialAction.NO_ACTION), "delete"),
    ((ReferentialAction.NO_ACTION, ReferentialAction.SET_NULL), "update"),
)
@parametrize_cases(
    "valid_columns",
    ((), "no-valid"),
    ((nullable_column,), "some-valid"),
)  # fmt: skip
def test_invalid_foreign_key_set_null(
    on_delete: ReferentialAction,
    on_update: ReferentialAction,
    valid_columns: tuple[Column, ...],
) -> None:
    """Reject SET NULL when a column is not nullable."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    columns = (*valid_columns, identity_column)
    for column in columns:
        table.add_column(column)
    column_names = tuple(column.name for column in columns)
    key = ForeignKey(
        columns=column_names,
        referenced_table=VALID_SCHEMA_TABLE,
        referenced_columns=column_names,
        on_delete=on_delete,
        on_update=on_update,
    )

    with pytest.raises(DBSpecModelError, match=MSG_FK_SET_NULL):
        table.add_key(key)

    assert table.foreign_keys == ()


@parametrize_cases(
    "action",
    (ReferentialAction.NO_ACTION, "no-action"),
    (ReferentialAction.CASCADE, "cascade"),
)
@parametrize_cases(
    "columns",
    ((identity_column,), "identity"),
    ((nullable_column,), "nullable"),
    ((default_column,), "default"),
    ((identity_column, nullable_column, default_column), "mixed"),
)
def test_valid_foreign_key_unrestricted_action(
    action: ReferentialAction, columns: tuple[Column, ...]
) -> None:
    """Accept NO ACTION and CASCADE for any column-type."""
    table = Table(identifier=VALID_SCHEMA_TABLE)
    for column in columns:
        table.add_column(column)
    column_names = tuple(column.name for column in columns)
    key = ForeignKey(
        columns=column_names,
        referenced_table=VALID_SCHEMA_TABLE,
        referenced_columns=column_names,
        on_delete=action,
        on_update=action,
    )
    table.add_key(key)

    assert table.foreign_keys == (key,)

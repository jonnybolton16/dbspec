"""DBSpec database schema model objects.

Defines Python objects for representing SQL database schema elements,
including tables, columns, and keys.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType

from dbspec.diagnostics import ModelDiagnostic
from dbspec.errors import DBSpecModelError
from dbspec.identifiers import is_identifier


def _strip_string_attrs(obj: object, *attrs: str) -> None:
    """Strip whitespace from the specified string attributes."""
    for attr_name in attrs:
        value = getattr(obj, attr_name)
        if value is not None:
            object.__setattr__(obj, attr_name, value.strip())


class DBSpecModel:
    """Base class for DBSpec models.

    All models representing any component of a DBSpec file should
    inherit from this class.
    """


class DBSpecFileModel(DBSpecModel):
    """Base class for DBSpec file type models.

    Models representing the main component of a DBSpec file, such as
    `Table`, should inherit from this class.
    """


@dataclass(frozen=True)
class Identity(DBSpecModel):
    """A column identity definition.

    For columns with the `IDENTITY` property.
    """

    seed: int = 1
    increment: int = 1

    def __post_init__(self) -> None:
        """Validate the identity's increment."""
        if self.increment == 0:
            msg = "Identity increment cannot be zero"
            raise DBSpecModelError(msg)


@dataclass(frozen=True)
class Column(DBSpecModel):
    """A table column definition."""

    name: str
    datatype: str
    nullable: bool
    identity: Identity | None = None
    default: str | None = None

    def __post_init__(self) -> None:
        """Validate the column's attributes.

        Check that:
          - the name is a valid identifier
          - the datatype is not empty
          - identity columns are not nullable and have no default value
          - the default value, if specified, is not empty
        """
        _strip_string_attrs(self, "name", "datatype", "default")

        if not is_identifier(self.name):
            msg = f"Column name {self.name!r} is not a valid identifier"
            raise DBSpecModelError(msg)

        if not self.datatype:
            msg = "Column datatype cannot be empty"
            raise DBSpecModelError(msg)

        if self.identity is not None:
            if self.nullable:
                msg = "Identity column cannot be nullable"
                raise DBSpecModelError(msg)
            if self.default is not None:
                msg = "Identity column cannot have a default value"
                raise DBSpecModelError(msg)

        if self.default is not None and not self.default:
            msg = "Column default value cannot be empty"
            raise DBSpecModelError(msg)

    def __str__(self) -> str:
        """Format the column using its name."""
        return self.name


@dataclass(frozen=True)
class Key(DBSpecModel):
    """A base table key definition.

    Subclasses include `PrimaryKey`, `UniqueKey` and `ForeignKey`.
    """

    columns: tuple[str, ...]

    def __post_init__(self) -> None:
        """Validate the key's columns.

        Check that:
          - there is at least one column
          - all column names are valid identifiers
          - there are no duplicate columns

        Column existence is checked at table level.
        """
        object.__setattr__(
            self, "columns", tuple(col.strip() for col in self.columns)
        )
        key_type = type(self).__name__

        if not self.columns:
            msg = f"{key_type} must have at least one column"
            raise DBSpecModelError(msg)

        if invalid := ", ".join(
            repr(col) for col in self.columns if not is_identifier(col)
        ):
            msg = f"{key_type} contains invalid column names: {invalid}"
            raise DBSpecModelError(msg)

        if dupes := ", ".join(
            repr(col)
            for col, count in Counter(self.columns).items()
            if count > 1
        ):
            msg = f"{key_type} contains duplicate columns: {dupes}"
            raise DBSpecModelError(msg)


@dataclass(frozen=True)
class PrimaryKey(Key):
    """A table primary key definition."""


@dataclass(frozen=True)
class UniqueKey(Key):
    """A table unique key definition."""


class ReferentialAction(StrEnum):
    """A foreign key referential action definition.

    For foreign keys with `ON DELETE`/`ON UPDATE` actions.
    """

    CASCADE = "CASCADE"
    NO_ACTION = "NO ACTION"
    SET_DEFAULT = "SET DEFAULT"
    SET_NULL = "SET NULL"


@dataclass(frozen=True)
class ForeignKey(Key):
    """A table foreign key definition."""

    ref_table: TableName
    ref_columns: tuple[str, ...]
    on_delete: ReferentialAction = ReferentialAction.NO_ACTION
    on_update: ReferentialAction = ReferentialAction.NO_ACTION

    def __post_init__(self) -> None:
        """Validate the foreign key's columns.

        Check that:
          - there is at least one local column (via the base Key class)
          - the column counts on either side of the reference match
          - all column names are valid identifiers
          - neither side contains duplicate columns

        Existence and validity of reference targets and referential
        actions are checked at table/database level.
        """
        super().__post_init__()

        object.__setattr__(
            self, "ref_columns", tuple(col.strip() for col in self.ref_columns)
        )
        key_type = type(self).__name__

        if len(self.columns) != len(self.ref_columns):
            msg = (
                f"{key_type} must have the same number "
                "of local and referenced columns"
            )
            raise DBSpecModelError(msg)

        if invalid := ", ".join(
            repr(col) for col in self.ref_columns if not is_identifier(col)
        ):
            msg = (
                f"{key_type} contains invalid "
                f"referenced column names: {invalid}"
            )
            raise DBSpecModelError(msg)

        if dupes := ", ".join(
            repr(col)
            for col, count in Counter(self.ref_columns).items()
            if count > 1
        ):
            msg = f"{key_type} contains duplicate referenced columns: {dupes}"
            raise DBSpecModelError(msg)

    @property
    def column_pairs(self) -> Iterator[tuple[str, str]]:
        """Yield corresponding local and referenced columns."""
        return zip(self.columns, self.ref_columns, strict=True)


@dataclass(frozen=True)
class TableName(DBSpecModel):
    """A table name definition.

    For fully-qualified table names, including their schema.
    """

    schema: str
    name: str

    def __post_init__(self) -> None:
        """Validate the schema and name identifiers."""
        _strip_string_attrs(self, "schema", "name")

        if not is_identifier(self.schema):
            msg = f"Schema {self.schema!r} is not a valid identifier"
            raise DBSpecModelError(msg)

        if not is_identifier(self.name):
            msg = f"Name {self.name!r} is not a valid identifier"
            raise DBSpecModelError(msg)

    def __str__(self) -> str:
        """Format the fully-qualified table name."""
        return f"{self.schema}.{self.name}"


@dataclass(frozen=True)
class Table(DBSpecFileModel):
    """A database table definition.

    Add columns and keys using the `add_column` and `add_key` methods.
    """

    identifier: TableName
    _columns: dict[str, Column] = field(default_factory=dict, init=False)
    primary_key: PrimaryKey | None = field(default=None, init=False)
    _unique_keys: list[UniqueKey] = field(default_factory=list, init=False)
    _foreign_keys: list[ForeignKey] = field(default_factory=list, init=False)

    @property
    def columns(self) -> MappingProxyType[str, Column]:
        """Return a read-only live view of the columns.

        Use `add_column` to add new entries.
        """
        return MappingProxyType(self._columns)

    @property
    def unique_keys(self) -> tuple[UniqueKey, ...]:
        """Return a read-only snapshot of the unique keys.

        Use `add_key` to add new entries.
        """
        return tuple(self._unique_keys)

    @property
    def foreign_keys(self) -> tuple[ForeignKey, ...]:
        """Return a read-only snapshot of the foreign keys.

        Use `add_key` to add new entries.
        """
        return tuple(self._foreign_keys)

    def __str__(self) -> str:
        """Format the table using its fully-qualified identifier.

        Delegate to the identifier's __str__ method.
        """
        return str(self.identifier)

    def add_column(self, column: Column) -> None:
        """Add a column to the table.

        Raises:
          DBSpecModelError: If:
           - the table already has a column with the same name
           - the column is a second identity column
        """
        if column.name in self._columns:
            msg = f"Table already has a column named {str(column)!r}"
            raise DBSpecModelError(msg)

        if column.identity and any(
            col.identity for col in self._columns.values()
        ):
            msg = "Table already has an identity column"
            raise DBSpecModelError(msg)

        self._columns[column.name] = column

    def add_key(self, key: Key) -> None:
        """Add a key to the table.

        Raises:
          DBSpecModelError: If:
           - the table has no columns
           - the key is of an unsupported type
           - the key's columns do not exist in the table
           - the key is a second primary key
           - the key is a primary key whose columns are nullable
           - the key is a foreign key whose columns are incompatible
             with its referential actions

           Existence and validity of foreign-key reference targets are
           checked at database level.
        """
        if not self._columns:
            msg = (
                "Cannot add a key to a table with "
                "no columns; add columns first"
            )
            raise DBSpecModelError(msg)

        key_type = type(key).__name__

        if not isinstance(key, (PrimaryKey, UniqueKey, ForeignKey)):
            msg = f"Unsupported key type: {key_type}"
            raise DBSpecModelError(msg)

        if missing := ", ".join(
            repr(col) for col in key.columns if col not in self._columns
        ):
            msg = f"{key_type} columns {missing} do not exist in the table"
            raise DBSpecModelError(msg)

        if isinstance(key, PrimaryKey):
            if self.primary_key is not None:
                msg = "Table already has a primary key"
                raise DBSpecModelError(msg)

            if any(self._columns[col].nullable for col in key.columns):
                msg = f"{key_type} cannot have nullable columns"
                raise DBSpecModelError(msg)

            object.__setattr__(self, "primary_key", key)

        elif isinstance(key, UniqueKey):
            self._unique_keys.append(key)

        elif isinstance(key, ForeignKey):
            if ReferentialAction.SET_DEFAULT in (
                key.on_delete,
                key.on_update,
            ) and not all(
                self._columns[col].default is not None
                or self._columns[col].nullable
                for col in key.columns
            ):
                msg = (
                    f"{key_type} can only use SET DEFAULT when each "
                    "of its columns has a default or is nullable"
                )
                raise DBSpecModelError(msg)

            if ReferentialAction.SET_NULL in (
                key.on_delete,
                key.on_update,
            ) and not all(self._columns[col].nullable for col in key.columns):
                msg = (
                    f"{key_type} can only use SET NULL "
                    "when each of its columns is nullable"
                )
                raise DBSpecModelError(msg)

            self._foreign_keys.append(key)

    def has_primary_or_unique_key(self, columns: tuple[str, ...]) -> bool:
        """Check if the given columns form a primary or unique key."""
        if self.primary_key and self.primary_key.columns == columns:
            return True
        return any(uq.columns == columns for uq in self.unique_keys)


@dataclass(frozen=True)
class Database(DBSpecModel):
    """A SQL database definition.

    Add tables using the `add_table` method.
    """

    _tables: dict[TableName, Table] = field(default_factory=dict, init=False)

    @property
    def tables(self) -> MappingProxyType[TableName, Table]:
        """Return a read-only live view of the tables.

        Use `add_table` to add new entries.
        """
        return MappingProxyType(self._tables)

    def add_table(self, table: Table) -> None:
        """Add a table to the database.

        Raises:
          DBSpecModelError: If the database already has a table with the
           same identifier.
        """
        if table.identifier in self._tables:
            msg = f"Database already has a table named {str(table)!r}"
            raise DBSpecModelError(msg)

        self._tables[table.identifier] = table

    def validate(self) -> None:
        """Validate the database.

        Raises:
          DBSpecModelError: If any validation checks fail:
           - Foreign keys:

            - Referenced tables and columns must exist
            - Referenced columns must form a primary or unique key
            - Column data types either side of the reference must match
        """
        errors: list[ModelDiagnostic] = []

        # validate foreign-key references
        for table in self.tables.values():
            for fk in table.foreign_keys:
                # referenced table exists
                ref_table = self.tables.get(fk.ref_table)
                if ref_table is None:
                    msg = (
                        f"Foreign key referenced table {str(fk.ref_table)!r} "
                        "does not exist in the database"
                    )
                    errors.append(ModelDiagnostic(msg, fk))
                    continue  # table existence required for further checks

                # referenced columns exist
                if missing := ", ".join(
                    repr(col)
                    for col in fk.ref_columns
                    if col not in ref_table.columns
                ):
                    msg = (
                        f"Foreign key referenced column(s) {missing} do not "
                        f"exist in its referenced table {str(ref_table)!r}"
                    )
                    errors.append(ModelDiagnostic(msg, (fk, ref_table)))
                    continue  # column existence required for further checks

                # referenced columns form a primary key/unique
                if not ref_table.has_primary_or_unique_key(fk.ref_columns):
                    col_names = ", ".join(map(repr, fk.ref_columns))
                    msg = (
                        f"Foreign key referenced column(s) {col_names} "
                        "do not form a primary key or unique constraint "
                        f"in its referenced table {str(ref_table)!r}"
                    )
                    errors.append(ModelDiagnostic(msg, (fk, ref_table)))

                # column data types match
                for col_name, ref_col_name in fk.column_pairs:
                    col = table.columns[col_name]
                    ref_col = ref_table.columns[ref_col_name]
                    if col.datatype != ref_col.datatype:
                        msg = (
                            f"Foreign key column {str(col)!r} and referenced "
                            f"column {str(ref_col)!r} have mismatched data "
                            f"types: {col.datatype!r} / {ref_col.datatype!r}"
                        )
                        errors.append(ModelDiagnostic(msg, (fk, col, ref_col)))

        if errors:
            raise DBSpecModelError(errors)

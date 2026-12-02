"""DBSpec database schema model objects.

Defines Python objects for representing SQL database schema elements,
including tables, columns, and keys.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum

from dbspec.errors import DBSpecModelError
from dbspec.identifiers import is_identifier


def _strip_string_attrs(obj: object, *attrs: str) -> None:
    """Strip whitespace from the specified string attributes."""
    for attr_name in attrs:
        value = getattr(obj, attr_name)
        if value is not None:
            object.__setattr__(obj, attr_name, value.strip())


@dataclass(frozen=True)
class Identity:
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
class Column:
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


@dataclass(frozen=True)
class Key:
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

    referenced_table: TableName
    referenced_columns: tuple[str, ...]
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
            self,
            "referenced_columns",
            tuple(col.strip() for col in self.referenced_columns),
        )
        key_type = type(self).__name__

        if len(self.columns) != len(self.referenced_columns):
            msg = (
                f"{key_type} must have the same number "
                "of local and referenced columns"
            )
            raise DBSpecModelError(msg)

        if invalid := ", ".join(
            repr(col)
            for col in self.referenced_columns
            if not is_identifier(col)
        ):
            msg = (
                f"{key_type} contains invalid "
                f"referenced column names: {invalid}"
            )
            raise DBSpecModelError(msg)

        if dupes := ", ".join(
            repr(col)
            for col, count in Counter(self.referenced_columns).items()
            if count > 1
        ):
            msg = f"{key_type} contains duplicate referenced columns: {dupes}"
            raise DBSpecModelError(msg)


@dataclass(frozen=True)
class TableName:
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


@dataclass(frozen=True)
class Table:
    """A database table definition."""

    identifier: TableName
    columns: dict[str, Column] = field(default_factory=dict)
    primary_key: PrimaryKey | None = None
    unique_keys: list[UniqueKey] = field(default_factory=list)
    foreign_keys: list[ForeignKey] = field(default_factory=list)


@dataclass(frozen=True)
class Database:
    """A SQL database definition."""

    tables: dict[TableName, Table] = field(default_factory=dict)

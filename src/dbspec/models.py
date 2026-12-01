"""DBSpec database schema model objects.

Defines Python objects for representing SQL database schema elements,
including tables, columns, and keys.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from dbspec.errors import DBSpecModelError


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


@dataclass(frozen=True)
class Key:
    """A base table key definition.

    Subclasses include `PrimaryKey`, `UniqueKey` and `ForeignKey`.
    """

    columns: tuple[str, ...]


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


@dataclass(frozen=True)
class TableName:
    """A table name definition.

    For fully-qualified table names, including their schema.
    """

    schema: str
    name: str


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

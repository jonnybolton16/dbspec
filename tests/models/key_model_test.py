"""DBSpec key model tests."""

import pytest

from dbspec.errors import DBSpecModelError
from dbspec.models import ForeignKey, Key, PrimaryKey, UniqueKey
from tests.utils import (
    EMPTY_DECLARATIONS,
    INVALID_IDENTIFIERS,
    VALID_IDENTIFIER,
    VALID_IDENTIFIER_TUPLE,
    VALID_IDENTIFIERS,
    VALID_SCHEMA_TABLE,
    escaped_repr,
    parametrize_cases,
)

# --------------
# Error messages
# --------------
MSG_COLUMNS_EMPTY = "{key_type} must have at least one column"
MSG_COLUMNS_INVALID = "{key_type} contains invalid column names: {columns}"
MSG_COLUMNS_DUPLICATE = "{key_type} contains duplicate columns: {columns}"
MSG_FK_COLUMN_COUNTS = (
    "ForeignKey must have the same number of local and referenced columns"
)
MSG_REF_COLUMNS_INVALID = (
    "ForeignKey contains invalid referenced column names: {columns}"
)
MSG_REF_COLUMNS_DUPLICATE = (
    "ForeignKey contains duplicate referenced columns: {columns}"
)


# -----------------------
# Column string stripping
# -----------------------
@parametrize_cases(
    "key_type",
    (PrimaryKey, "pk"),
    (UniqueKey, "uq"),
    (ForeignKey, "fk"),
)  # fmt: skip
def test_column_string_stripping(key_type: type[Key]) -> None:
    """Strip whitespace from column names."""
    columns = tuple(f"  {name}  " for name in VALID_IDENTIFIER_TUPLE)
    if key_type is ForeignKey:
        key = key_type(
            columns=columns,
            referenced_table=VALID_SCHEMA_TABLE,
            referenced_columns=tuple(reversed(columns)),
        )

        assert key.columns == VALID_IDENTIFIER_TUPLE
        assert key.referenced_columns == tuple(
            reversed(VALID_IDENTIFIER_TUPLE)
        )

    else:
        key = key_type(columns=columns)

        assert key.columns == VALID_IDENTIFIER_TUPLE


# -----------------------
# Local-column validation
# -----------------------
@parametrize_cases(
    "key_type",
    (PrimaryKey, "pk"),
    (UniqueKey, "uq"),
)  # fmt: skip
def test_valid_local_columns(key_type: type[Key]) -> None:
    """Accept one or more distinct local columns."""
    key_type(columns=(VALID_IDENTIFIER,))
    key_type(columns=VALID_IDENTIFIER_TUPLE)


@parametrize_cases(
    "key_type",
    (PrimaryKey, "pk"),
    (UniqueKey, "uq"),
    (ForeignKey, "fk"),
)  # fmt: skip
def test_invalid_local_columns_empty(key_type: type[Key]) -> None:
    """Reject no local columns."""
    with pytest.raises(
        DBSpecModelError,
        match=MSG_COLUMNS_EMPTY.format(key_type=key_type.__name__),
    ):
        if key_type is ForeignKey:
            key_type(
                columns=(),
                referenced_table=VALID_SCHEMA_TABLE,
                referenced_columns=(),
            )
        else:
            key_type(columns=())


@parametrize_cases(
    "key_type",
    (PrimaryKey, "pk"),
    (UniqueKey, "uq"),
    (ForeignKey, "fk"),
)  # fmt: skip
@parametrize_cases("name", *VALID_IDENTIFIERS)
def test_valid_local_column_name(key_type: type[Key], name: str) -> None:
    """Accept a valid local column identifier."""
    if key_type is ForeignKey:
        key_type(
            columns=(name,),
            referenced_table=VALID_SCHEMA_TABLE,
            referenced_columns=(VALID_IDENTIFIER,),
        )
    else:
        key_type(columns=(name,))


@parametrize_cases(
    "key_type",
    (PrimaryKey, "pk"),
    (UniqueKey, "uq"),
    (ForeignKey, "fk"),
)  # fmt: skip
@parametrize_cases("name", *INVALID_IDENTIFIERS, *EMPTY_DECLARATIONS)
def test_invalid_local_column_name(key_type: type[Key], name: str) -> None:
    """Reject an invalid or empty local column identifier."""
    with pytest.raises(
        DBSpecModelError,
        match=MSG_COLUMNS_INVALID.format(
            key_type=key_type.__name__, columns=escaped_repr(name.strip())
        ),
    ):
        if key_type is ForeignKey:
            key_type(
                columns=(name,),
                referenced_table=VALID_SCHEMA_TABLE,
                referenced_columns=(VALID_IDENTIFIER,),
            )
        else:
            key_type(columns=(name,))


@parametrize_cases(
    "key_type",
    (PrimaryKey, "pk"),
    (UniqueKey, "uq"),
    (ForeignKey, "fk"),
)  # fmt: skip
@parametrize_cases(
    "columns",
    (("id", "id"), "raw"),
    (("id", " id "), "after-stripping"),
)  # fmt: skip
def test_invalid_local_columns_duplicates(
    key_type: type[Key], columns: tuple[str, ...]
) -> None:
    """Reject duplicate local columns after stripping."""
    with pytest.raises(
        DBSpecModelError,
        match=MSG_COLUMNS_DUPLICATE.format(
            key_type=key_type.__name__, columns=escaped_repr("id")
        ),
    ):
        if key_type is ForeignKey:
            key_type(
                columns=columns,
                referenced_table=VALID_SCHEMA_TABLE,
                referenced_columns=("id", "other"),
            )
        else:
            key_type(columns=columns)


# ----------------------------
# Referenced-column validation
# ----------------------------
def test_valid_foreign_key_column_counts() -> None:
    """Accept matching local and referenced column-counts."""
    ForeignKey(
        columns=(VALID_IDENTIFIER,),
        referenced_table=VALID_SCHEMA_TABLE,
        referenced_columns=(VALID_IDENTIFIER,),
    )
    ForeignKey(
        columns=VALID_IDENTIFIER_TUPLE,
        referenced_table=VALID_SCHEMA_TABLE,
        referenced_columns=VALID_IDENTIFIER_TUPLE,
    )


@parametrize_cases(
    ("columns", "referenced_columns"),
    ((("id", "user_id"), ("org_id",)), "more-local"),
    ((("id",), ("user_id", "org_id")), "more-referenced"),
    ((("id",), ()), "no-referenced"),
)
def test_invalid_foreign_key_column_counts(
    columns: tuple[str, ...], referenced_columns: tuple[str, ...]
) -> None:
    """Reject mismatched local and referenced column counts."""
    with pytest.raises(DBSpecModelError, match=MSG_FK_COLUMN_COUNTS):
        ForeignKey(
            columns=columns,
            referenced_table=VALID_SCHEMA_TABLE,
            referenced_columns=referenced_columns,
        )


@parametrize_cases("name", *VALID_IDENTIFIERS)
def test_valid_referenced_column_name(name: str) -> None:
    """Accept a valid referenced column identifier."""
    ForeignKey(
        columns=(VALID_IDENTIFIER,),
        referenced_table=VALID_SCHEMA_TABLE,
        referenced_columns=(name,),
    )


@parametrize_cases("name", *INVALID_IDENTIFIERS, *EMPTY_DECLARATIONS)
def test_invalid_referenced_column_name(name: str) -> None:
    """Reject an invalid or empty referenced column identifier."""
    with pytest.raises(
        DBSpecModelError,
        match=MSG_REF_COLUMNS_INVALID.format(
            columns=escaped_repr(name.strip())
        ),
    ):
        ForeignKey(
            columns=(VALID_IDENTIFIER,),
            referenced_table=VALID_SCHEMA_TABLE,
            referenced_columns=(name,),
        )


@parametrize_cases(
    "columns",
    (("id", "id"), "raw"),
    (("id", " id "), "after-stripping"),
)  # fmt: skip
def test_invalid_referenced_columns_duplicates(
    columns: tuple[str, ...],
) -> None:
    """Reject duplicate referenced columns after stripping."""
    with pytest.raises(
        DBSpecModelError,
        match=MSG_REF_COLUMNS_DUPLICATE.format(columns=escaped_repr("id")),
    ):
        ForeignKey(
            columns=("id", "other"),
            referenced_table=VALID_SCHEMA_TABLE,
            referenced_columns=columns,
        )

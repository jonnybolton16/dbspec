"""DBSpec table file parser tests."""

from collections.abc import Iterable

import pytest

from dbspec.errors import DBSpecFileError
from dbspec.models import Table
from dbspec.parser import DBSpecLine, parse_table_file
from tests.utils import VALID_SCHEMA_TABLE_FORMAT, parametrize_cases

# --------------
# Error messages
# --------------
MSG_CATEGORY_UNKNOWN = "Unrecognized category: {category}"
MSG_COLUMNS_MISSING = "Table files must contain at least one column"
MSG_COLUMN_DUPLICATE = "Duplicate column: {name}"
MSG_IDENTITY_MULTIPLE = "Multiple identity columns declared"
MSG_PK_MULTIPLE = "Multiple primary keys declared"


# -------------------------
# Rejection helper function
# -------------------------
# TODO: move to utils
def make_dbspec_lines(*lines: str) -> list[DBSpecLine]:
    """Create a list of DBSpecLines from individual input lines."""
    return [DBSpecLine(line_no, text) for line_no, text in enumerate(lines, 1)]


def reject(
    lines: Iterable[DBSpecLine], error_info: int | Iterable[str]
) -> None:
    """Reject a table file with the expected errors."""
    with pytest.raises(DBSpecFileError) as exc_info:
        parse_table_file(lines)

    errors = exc_info.value.args[0]
    if isinstance(error_info, int):
        assert len(errors) == error_info
    elif isinstance(error_info, Iterable):
        for error, expected in zip(errors, error_info, strict=True):
            assert error.args[0] == expected


# -----------------
# Table and columns
# -----------------
def test_valid_table_and_columns() -> None:
    """Parse first line as a table and following lines as columns."""
    table = parse_table_file(
        make_dbspec_lines(
            f"TABLE {VALID_SCHEMA_TABLE_FORMAT}",
            "id INT IDENTITY",
            "name VARCHAR(100) NOT NULL",
        )
    )

    assert isinstance(table, Table)
    assert len(table.columns) == 2


def test_invalid_table_declaration_missing() -> None:
    """Reject a missing table declaration."""
    reject(
        make_dbspec_lines("id INT IDENTITY", "name VARCHAR(100) NOT NULL"), 1
    )


def test_invalid_table_and_columns() -> None:
    """Collect errors from invalid table and column declarations."""
    reject(
        make_dbspec_lines(
            "INVALID TABLE DECLARATION",
            "id INT IDENTITY",
            "INVALID COLUMN DECLARATION",
        ),
        2,
    )


# ----------
# Categories
# ----------
@parametrize_cases(
    "column_header",
    ((), "implicit-columns"),
    (("@@ COLUMNS",), "explicit-columns"),
)  # fmt: skip
def test_valid_category_switch(column_header: tuple[str, ...]) -> None:
    """Accept multi-cased optional-column, key and repeated headers."""
    table = parse_table_file(
        make_dbspec_lines(
            f"TABLE {VALID_SCHEMA_TABLE_FORMAT}",
            *column_header,
            "id INT IDENTITY",
            "@@ KEYS",
            "PRIMARY KEY id",
            "@@ columns",
            "name VARCHAR(100) NOT NULL",
            "@@ KeYs",
            "UNIQUE name",
            "FOREIGN KEY name REFERENCES dbo.users(name)",
        )
    )

    assert isinstance(table, Table)
    assert len(table.columns) == 2
    assert table.primary_key is not None
    assert len(table.unique_keys) == 1
    assert len(table.foreign_keys) == 1


### unrecognized categories ###
@parametrize_cases(
    ("lines", "message"),
    ((("@@ UNKNOWN", "@@ KEYS"), MSG_CATEGORY_UNKNOWN), "no-skipped-lines"),
    (
        (
            ("@@ UNKNOWN", "ignored", "@@ KEYS"),
            MSG_CATEGORY_UNKNOWN + "; skipped line {x}",
        ),
        "one-skipped-line",
    ),
    (
        (
            ("@@ UNKNOWN", "ignored", "also ignored", "@@ KEYS"),
            MSG_CATEGORY_UNKNOWN + "; skipped lines {x} to {y}",
        ),
        "multiple-skipped-lines",
    ),
    (
        (
            ("@@ UNKNOWN", "ignored"),
            MSG_CATEGORY_UNKNOWN + "; skipped lines {x} to end",
        ),
        "skipped-to-end",
    ),
    (
        (("@@ UNKNOWN",), MSG_CATEGORY_UNKNOWN + "; skipped lines {x} to end"),
        "category-at-end",
    ),
)
def test_invalid_category_unrecognized(
    lines: tuple[str, ...], message: str
) -> None:
    """Reject an unrecognized category and report skipped lines."""
    lines_before_unknown = (
        f"TABLE {VALID_SCHEMA_TABLE_FORMAT}",
        "@@ COLUMNS",
        "id INT IDENTITY",
    )

    reject(
        make_dbspec_lines(*lines_before_unknown, *lines),
        [
            message.format(
                category=repr("UNKNOWN"),
                x=len(lines_before_unknown) + 2,
                y=len(lines_before_unknown) + len(lines) - 1,
            )
        ],
    )


def test_invalid_category_multiple_non_contiguous() -> None:
    """Reject multiple categories with non-contiguous line numbers."""
    reject(
        (
            DBSpecLine(1, f"TABLE {VALID_SCHEMA_TABLE_FORMAT}"),
            DBSpecLine(3, "id INT IDENTITY"),
            DBSpecLine(5, "@@ UNKNOWN_NONE"),
            DBSpecLine(6, "@@ COLUMNS"),
            DBSpecLine(8, "@@ UNKNOWN_ONE"),
            DBSpecLine(10, "@@ KEYS"),
            DBSpecLine(13, "@@ UNKNOWN_MULTIPLE"),
            DBSpecLine(17, "@@ COLUMNS"),
            DBSpecLine(20, "@@ UNKNOWN_END"),
        ),
        (
            MSG_CATEGORY_UNKNOWN.format(category=repr("UNKNOWN_NONE")),
            (
                f"{MSG_CATEGORY_UNKNOWN.format(category=repr('UNKNOWN_ONE'))}"
                "; skipped line 9"
            ),
            (
                f"{MSG_CATEGORY_UNKNOWN.format(category=repr('UNKNOWN_MULTIPLE'))}"
                "; skipped lines 14 to 16"
            ),
            (
                f"{MSG_CATEGORY_UNKNOWN.format(category=repr('UNKNOWN_END'))}"
                "; skipped lines 21 to end"
            ),
        ),
    )


def test_invalid_category_resume_parsing() -> None:
    """Collect further errors after leaving an unknown category."""
    reject(
        make_dbspec_lines(
            f"TABLE {VALID_SCHEMA_TABLE_FORMAT}",
            "id INT IDENTITY",
            "INVALID COLUMN DECLARATION",
            "@@ UNKNOWN",
            "ignored",
            "@@ KEYS",
            "PRIMARY KEY id",
            "INVALID KEY DECLARATION",
        ),
        3,
    )


# ---------------------
# File-level validation
# ---------------------
def test_invalid_no_columns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Report missing columns before attempting to build table."""
    monkeypatch.setattr(
        Table,
        "add_column",
        lambda _, __: pytest.fail(
            "Table.add_column() called with validation errors"
        ),
    )
    monkeypatch.setattr(
        Table,
        "add_key",
        lambda _, __: pytest.fail(
            "Table.add_key() called with validation errors"
        ),
    )

    reject(
        make_dbspec_lines(
            f"TABLE {VALID_SCHEMA_TABLE_FORMAT}",
            "@@ KEYS",
            "PRIMARY KEY id",
            "UNIQUE name",
            "FOREIGN KEY name REFERENCES dbo.users(name)",
        ),
        [MSG_COLUMNS_MISSING],
    )


def test_invalid_validation_errors_before_model_build(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Report all validation errors before attempting to build table."""
    monkeypatch.setattr(
        Table,
        "add_column",
        lambda _, __: pytest.fail(
            "Table.add_column() called with validation errors"
        ),
    )
    monkeypatch.setattr(
        Table,
        "add_key",
        lambda _, __: pytest.fail(
            "Table.add_key() called with validation errors"
        ),
    )

    reject(
        make_dbspec_lines(
            f"TABLE {VALID_SCHEMA_TABLE_FORMAT}",
            "id INT IDENTITY",
            "name INT IDENTITY",
            "name VARCHAR(100) NOT NULL",
            "@@ KEYS",
            "PRIMARY KEY id",
            "PRIMARY KEY name",
        ),
        (
            MSG_COLUMN_DUPLICATE.format(name=repr("name")),
            MSG_IDENTITY_MULTIPLE,
            MSG_PK_MULTIPLE,
        ),
    )


# --------------
# Model building
# --------------
def test_valid_build_keys_after_columns() -> None:
    """Build keys after columns, even when keys are declared first."""
    table = parse_table_file(
        make_dbspec_lines(
            f"TABLE {VALID_SCHEMA_TABLE_FORMAT}",
            "@@ KEYS",
            "PRIMARY KEY id",
            "UNIQUE name",
            "FOREIGN KEY name REFERENCES dbo.users(name)",
            "@@ COLUMNS",
            "id INT IDENTITY",
            "name VARCHAR(100) NOT NULL",
        )
    )

    assert isinstance(table, Table)
    assert len(table.columns) == 2
    assert table.primary_key is not None
    assert len(table.unique_keys) == 1
    assert len(table.foreign_keys) == 1


def test_invalid_build_errors() -> None:
    """Collect table-build errors."""
    reject(
        make_dbspec_lines(
            f"TABLE {VALID_SCHEMA_TABLE_FORMAT}",
            "id INT NULL",
            "name VARCHAR(100) NOT NULL",
            "@@ KEYS",
            "PRIMARY KEY id",
            "UNIQUE missing",
            "FOREIGN KEY name REFERENCES dbo.users(name) ON DELETE SET NULL",
        ),
        3,
    )

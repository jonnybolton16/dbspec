"""DBSpec file parser tests."""

from collections.abc import Callable
from pathlib import Path
from re import escape

import pytest

from dbspec.errors import DBSpecFileError
from dbspec.models import DBSpecFileModel, Table
from dbspec.parser import parse_dbspec_file
from tests.utils import (
    EMPTY_DECLARATIONS,
    VALID_SCHEMA_TABLE_FORMAT,
    WHITESPACE_SEPARATORS,
    make_dbspec_file,
    parametrize_cases,
)

# --------------
# Error messages
# --------------
MSG_FILE_NOT_FOUND = r"\[Errno 2\] No such file or directory: "
MSG_PERMISSION = r"\[Errno 13\] Permission denied: "
MSG_IS_A_DIRECTORY = r"\[Errno 21\] Is a directory: "
MSG_CONTENT_EMPTY = "No non-blank, non-comment lines found"
MSG_TYPE_UNRECOGNIZED = "Unrecognized DBSpec file type: {type}"


# -------------------------
# Rejection helper function
# -------------------------
def reject(
    file_path: Path, message: str | None = None
) -> pytest.ExceptionInfo[DBSpecFileError]:
    """Reject a DBSpec file with the expected error message."""
    with pytest.raises(DBSpecFileError, match=message) as exc_info:
        parse_dbspec_file(file_path)
    return exc_info


# ---------------
# Content-reading
# ---------------
def test_invalid_missing_file(tmp_path: Path) -> None:
    """Reraise missing-file OSError as DBSpecFileError."""
    reject(make_dbspec_file(tmp_path), MSG_FILE_NOT_FOUND)


def test_invalid_permissions(tmp_path: Path) -> None:
    """Reraise permission-denied OSError as DBSpecFileError."""
    invalid_permissions = make_dbspec_file(
        tmp_path, f"TABLE {VALID_SCHEMA_TABLE_FORMAT}\nid INT IDENTITY"
    )

    invalid_permissions.chmod(0o000)
    try:
        reject(invalid_permissions, MSG_PERMISSION)
    finally:
        invalid_permissions.chmod(0o644)


def test_invalid_is_a_directory(tmp_path: Path) -> None:
    """Reraise is-directory OSError as DBSpecFileError."""
    dir_path = tmp_path / "not_a_file"
    dir_path.mkdir()

    reject(dir_path, MSG_IS_A_DIRECTORY)


def test_invalid_encoding(tmp_path: Path) -> None:
    """Reraise UnicodeDecodeError as DBSpecFileError."""
    exc_info = reject(make_dbspec_file(tmp_path, b"\x80\x81\x82\x83"))

    assert isinstance(exc_info.value.__cause__, UnicodeDecodeError)


# --------------
# Line-splitting
# --------------
def test_valid_blank_lines(tmp_path: Path) -> None:
    """Skip blank lines."""
    blank_lines = "\n".join(line for line, _ in EMPTY_DECLARATIONS)
    result = parse_dbspec_file(
        make_dbspec_file(
            tmp_path,
            (
                f"{blank_lines}\n"
                f"TABLE {VALID_SCHEMA_TABLE_FORMAT}\n"
                f"{blank_lines}\n"
                "id INT IDENTITY\n"
                f"{blank_lines}"
            ),
        )
    )

    assert isinstance(result, DBSpecFileModel)


def test_valid_comment_lines(tmp_path: Path) -> None:
    """Skip comment lines, including those with leading whitespace."""
    comment_lines = "\n".join(
        f"{whitespace}-- This is a comment"
        for whitespace, _ in EMPTY_DECLARATIONS
    )
    result = parse_dbspec_file(
        make_dbspec_file(
            tmp_path,
            (
                f"{comment_lines}\n"
                f"TABLE {VALID_SCHEMA_TABLE_FORMAT}\n"
                f"{comment_lines}\n"
                "id INT IDENTITY\n"
                f"{comment_lines}\n"
            ),
        )
    )

    assert isinstance(result, DBSpecFileModel)


@pytest.mark.skip(reason="TODO: Requires diagnostics")
def test_valid_line_numbers(tmp_path: Path) -> None:
    """Preserve original line numbers when filtering blanks/comments."""


@parametrize_cases(
    "content",
    *EMPTY_DECLARATIONS,
    ("\n".join(line for line, _ in EMPTY_DECLARATIONS), "mixed-whitespace"),
    ("-- comment 1\n-- comment 2", "comments-only"),
)
def test_invalid_no_content(tmp_path: Path, content: str) -> None:
    """Reject empty, whitespace-only and comment-only files."""
    reject(make_dbspec_file(tmp_path, content), MSG_CONTENT_EMPTY)


# -------------------
# File type detection
# -------------------
@parametrize_cases("whitespace", *WHITESPACE_SEPARATORS)
@parametrize_cases(
    ("keyword", "file_body", "model_type"),
    (
        ("TABLE", f"{VALID_SCHEMA_TABLE_FORMAT}\nid INT IDENTITY", Table),
        "table",
    ),
)
@parametrize_cases(
    "case",
    (str.upper, "uppercase"),
    (str.lower, "lowercase"),
    (str.title, "mixed-case"),
)
def test_valid_file_type(
    tmp_path: Path,
    case: Callable[[str], str],
    keyword: str,
    file_body: str,
    model_type: type[DBSpecFileModel],
    whitespace: str,
) -> None:
    """Recognize a file-type keyword with varied case and whitespace."""
    result = parse_dbspec_file(
        make_dbspec_file(tmp_path, f"{case(keyword)}{whitespace}{file_body}")
    )

    assert isinstance(result, model_type)


def test_invalid_file_type_unrecognized(tmp_path: Path) -> None:
    """Reject an unrecognized file-type keyword."""
    reject(
        make_dbspec_file(tmp_path, f"UNKNOWN {VALID_SCHEMA_TABLE_FORMAT}"),
        MSG_TYPE_UNRECOGNIZED.format(type=repr("UNKNOWN")),
    )


@parametrize_cases(
    "sep",
    ("", "no-separator"),
    ("(", "punctuation")
)  # fmt: skip
def test_invalid_file_type_no_separator(tmp_path: Path, sep: str) -> None:
    """Reject a file-type keyword without a whitespace separator."""
    file_type = f"TABLE{sep}{VALID_SCHEMA_TABLE_FORMAT}"

    reject(
        make_dbspec_file(tmp_path, file_type),
        MSG_TYPE_UNRECOGNIZED.format(type=escape(repr(file_type))),
    )


@pytest.mark.skip(reason="TODO: Requires diagnostics")
def test_invalid_file_type_keyword_without_declaration(tmp_path: Path) -> None:
    """Dispatch a standalone keyword to its parser."""

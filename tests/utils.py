"""DBSpec test utilities."""

from pathlib import Path
from re import escape
from typing import Any
from uuid import uuid4

import pytest

from dbspec.models import TableName


# -------
# Helpers
# -------
def escaped_repr(text: str) -> str:
    """Return a regex-escaped quoted string."""
    return escape(repr(text))


def make_dbspec_file(
    tmp_dir: Path,
    content: str | bytes | None = None,
    file_type: str = ".dbspec",
) -> Path:
    """Return a unique path, writing content if provided."""
    file_path = tmp_dir / f"{uuid4()}{file_type}"

    if isinstance(content, str):
        file_path.write_text(content)
    elif isinstance(content, bytes):
        file_path.write_bytes(content)

    return file_path


def parametrize_cases(
    argnames: str | tuple[str, ...], *cases: tuple[Any, str]
) -> pytest.MarkDecorator:
    """Parametrize a test using value/id case tuples.

    Both single- and multi-valued `cases` are supported, in the form:
    - single: `(value, id)`, where `value` is a single object (which may
      itself be a tuple)
    - multi: `(values, id)`, where `values` is a tuple of objects

    Single-valued cases are indicated by a single-string `argnames`. In
    this case, if `value` is a tuple, it is not unpacked, and is instead
    treated as the single value for the single argument.

    Multi-valued cases are indicated by a tuple-of-strings `argnames`.
    In this case, the `values` tuple is unpacked, with each value
    corresponding to the same-index argument.

    In either case, `id` is an id string for the test case.
    """
    multi = isinstance(argnames, tuple)

    return pytest.mark.parametrize(
        argnames,
        [
            pytest.param(*(values if multi else (values,)), id=case_id)
            for values, case_id in cases
        ],
    )


# ----------
# Whitespace
# ----------
WHITESPACE_SEPARATORS = (
    (" ", "single-space"),
    ("    ", "multiple-spaces"),
    ("\t", "tab"),
    (" \t ", "mixed"),
)
EMPTY_DECLARATIONS = (
    ("", "empty_blank"),
    *((sep, f"empty_{case_id}") for sep, case_id in WHITESPACE_SEPARATORS),
)


# -----------
# Identifiers
# -----------
VALID_IDENTIFIERS = (
    ("dbo", "lowercase-letters"),
    ("MY_TABLE", "uppercase-letters-and-underscores"),
    ("Column0123456789", "mixed-case-letters-and-digits"),
    ("Ab1_", "all-character-types"),
    ("_orgs", "leading-underscore"),
    ("[dbo]", "unnecessary-brackets"),
    ("[123abc]", "leading-digit-with-brackets"),
    ("[café]", "non-ascii-with-brackets"),
    ("[aB '5~@]]#)]", "other-characters-with-brackets"),
)
VALID_IDENTIFIER_TUPLE = tuple(
    identifier for identifier, _ in VALID_IDENTIFIERS
)
VALID_IDENTIFIER = VALID_IDENTIFIER_TUPLE[0]
INVALID_IDENTIFIERS = (
    ("[]", "empty-with-brackets"),
    ("123abc", "leading-digit-without-brackets"),
    ("café", "non-ascii-without-brackets"),
    ("aB '5~@]]#)", "other-characters-without-brackets"),
    ("[aB '5~@]#)]", "unescaped-closing-bracket"),
    ("(123abc)", "round-not-square-brackets"),
    ("123abc]", "missing-opening-bracket"),
    ("[123abc", "missing-closing-bracket"),
    ("[[123abc]]", "trailing-escaped-closing-bracket"),
)


# -----------------------------
# <schema>.<table_name> formats
# -----------------------------
SCHEMA = "dbo"
TABLE_NAME = "organisations"
VALID_SCHEMA_TABLE_FORMAT = f"{SCHEMA}.{TABLE_NAME}"
VALID_SCHEMA_TABLE = TableName(SCHEMA, TABLE_NAME)
INVALID_SCHEMA_TABLE_FORMATS = (
    (f"{TABLE_NAME}", "single-identifier"),
    (f".{TABLE_NAME}", "missing-schema"),
    (f"{SCHEMA}.", "missing-table-name"),
    (f"{SCHEMA} {TABLE_NAME}", "incorrect-separator-space"),
    (f"{SCHEMA}-{TABLE_NAME}", "incorrect-separator-punctuation"),
    (f"{SCHEMA} .{TABLE_NAME}", "space-before-separator"),
    (f"{SCHEMA}. {TABLE_NAME}", "space-after-separator"),
    (f"{VALID_SCHEMA_TABLE_FORMAT}.extra", "additional-identifier"),
)

"""DBSpec database loader tests."""

from collections.abc import Callable, Iterable
import os
from pathlib import Path

import pytest

from dbspec.errors import DBSpecLoadError
from dbspec.loader import SymlinkPolicy, load_database
from dbspec.models import Database
from tests.utils import (
    VALID_SCHEMA_TABLE_FORMAT,
    make_dbspec_file,
    parametrize_cases,
)

# --------------
# Error messages
# --------------
MSG_PATH_RESOLUTION = "Could not resolve path {path}: {e}"
MSG_SYMLINK_TARGET_NOT_FOUND = "symlink target {target} not found"
MSG_NOT_DBSPEC_FILE = r"Not a \.dbspec file: {path}"
MSG_DIRECTORY_TRAVERSAL = "Error traversing directory: "
MSG_SYMLINK_ENCOUNTERED = (
    "Symlink encountered while traversing directory: {path}"
)
MSG_PATH_NOT_FILE_OR_DIRECTORY = "Path is not a file or directory: {path}"
MSG_NO_DBSPEC_FILES = r"No \.dbspec files found"
MSG_DUPLICATE_TABLE = "Duplicate table definition for {table}"
MSG_FK_REF_TABLE_MISSING = (
    "Foreign key referenced table {table} does not exist in the database"
)
MSG_FK_REF_COLS_MISSING = (
    "Foreign key referenced column(s) {columns} "
    "do not exist in its referenced table {table}"
)
MSG_FK_REF_NOT_PK_OR_UQ = (
    "Foreign key referenced column(s) {columns} do not form a "
    "primary key or unique constraint in its referenced table {table}"
)
MSG_FK_REF_DATATYPE_MISMATCH = (
    "Foreign key column {col_name} and referenced column "
    "{ref_name} have mismatched data types: {col_type} / {ref_type}"
)


# -------------------------
# Rejection helper function
# -------------------------
def reject(
    path: str | Path,
    symlink_policy: SymlinkPolicy = SymlinkPolicy.RAISE,
    error_info: str | int | Iterable[str] | None = None,
) -> None:
    """Reject a database load with the expected error(s)."""
    message = error_info if isinstance(error_info, str) else None
    with pytest.raises(DBSpecLoadError, match=message) as exc_info:
        load_database(path, symlink_policy)

    if isinstance(error_info, str):
        return

    errors = exc_info.value.args[0]
    if isinstance(error_info, int):
        assert len(errors) == error_info
    elif isinstance(error_info, Iterable):
        for error, expected in zip(errors, error_info, strict=True):
            assert error.args[0] == expected


# ---------------
# Path-resolution
# ---------------
@parametrize_cases(
    ("make_path", "e"),
    (
        (
            lambda tmp: tmp / "missing",
            r"\[Errno 2\] No such file or directory: ",
        ),
        "missing",
    ),
    (
        (
            lambda tmp: make_dbspec_file(tmp, "") / "child",
            r"\[Errno 20\] Not a directory: ",
        ),
        "not-directory",
    ),
)
def test_invalid_path_resolution(
    tmp_path: Path, make_path: Callable[[Path], Path], e: str
) -> None:
    """Reraise a generic OSError as DBSpecLoadError."""
    path = make_path(tmp_path)

    reject(
        path, error_info=MSG_PATH_RESOLUTION.format(path=repr(str(path)), e=e)
    )


@parametrize_cases(
    "target_kind",
    ("relative", "relative"),
    ("absolute", "absolute"),
)  # fmt: skip
def test_invalid_dangling_symlink(tmp_path: Path, target_kind: str) -> None:
    """Reraise a dangling-symlink OSError as DBSpecLoadError."""
    symlink = tmp_path / "symlink.dbspec"
    target = "missing.dbspec"
    if target_kind == "absolute":
        target = tmp_path / target
    symlink.symlink_to(target)

    reject(
        symlink,
        error_info=MSG_PATH_RESOLUTION.format(
            path=repr(str(symlink)),
            e=MSG_SYMLINK_TARGET_NOT_FOUND.format(target=repr(str(target))),
        ),
    )


@parametrize_cases(
    "symlink_policy",
    (SymlinkPolicy.FOLLOW, "follow"),
    (SymlinkPolicy.RAISE, "raise"),
    (SymlinkPolicy.SKIP, "skip"),
)
@parametrize_cases(
    "target_kind",
    ("file", "file"),
    ("directory", "directory"),
)  # fmt: skip
def test_valid_explicit_symlink(
    tmp_path: Path, target_kind: str, symlink_policy: SymlinkPolicy
) -> None:
    """Follow explicitly-specified symlinks, regardless of policy."""
    actual_dir = tmp_path / "actual"
    actual_dir.mkdir()
    actual_file = make_dbspec_file(
        actual_dir, f"TABLE {VALID_SCHEMA_TABLE_FORMAT}\nid INT IDENTITY"
    )

    target = actual_file if target_kind == "file" else actual_dir
    symlink = tmp_path / ("link.dbspec" if target_kind == "file" else "link")
    symlink.symlink_to(target, target_is_directory=target_kind == "directory")

    db = load_database(symlink, symlink_policy)

    assert len(db.tables) == 1


# -----------
# Single file
# -----------
def test_valid_single_file(tmp_path: Path) -> None:
    """Load a single .dbspec file."""
    file_path = make_dbspec_file(
        tmp_path, f"TABLE {VALID_SCHEMA_TABLE_FORMAT}\nid INT IDENTITY"
    )
    db = load_database(file_path)

    assert len(db.tables) == 1


def test_valid_string_arg(tmp_path: Path) -> None:
    """Accept a string arg in `load_database`."""
    file_path = make_dbspec_file(
        tmp_path, f"TABLE {VALID_SCHEMA_TABLE_FORMAT}\nid INT IDENTITY"
    )
    db = load_database(str(file_path))

    assert len(db.tables) == 1


def test_invalid_extension(tmp_path: Path) -> None:
    """Reject a non-.dbspec file."""
    file_path = make_dbspec_file(
        tmp_path, f"TABLE {VALID_SCHEMA_TABLE_FORMAT}\nid INT IDENTITY", ".txt"
    )

    reject(
        file_path,
        error_info=MSG_NOT_DBSPEC_FILE.format(path=repr(str(file_path))),
    )


# ---------
# Directory
# ---------
def test_valid_directory(tmp_path: Path) -> None:
    """Load multiple .dbspec files from a directory."""
    make_dbspec_file(tmp_path, "TABLE dbo.table1\nid INT IDENTITY")
    make_dbspec_file(tmp_path, "TABLE dbo.table2\nid INT IDENTITY")
    db = load_database(tmp_path)

    assert len(db.tables) == 2


def test_valid_directory_nested_subdirectories(tmp_path: Path) -> None:
    """Recursively load .dbspec files from subdirectories."""
    make_dbspec_file(tmp_path, "TABLE dbo.table1\nid INT IDENTITY")

    subdir = tmp_path / "nested"
    subdir.mkdir()
    make_dbspec_file(subdir, "TABLE dbo.table2\nid INT IDENTITY")

    deeper = subdir / "deeper"
    deeper.mkdir()
    make_dbspec_file(deeper, "TABLE dbo.table3\nid INT IDENTITY")

    db = load_database(tmp_path)

    assert len(db.tables) == 3


def test_valid_directory_ignore_non_dbspec_files(tmp_path: Path) -> None:
    """Skip non-.dbspec files."""
    make_dbspec_file(
        tmp_path, f"TABLE {VALID_SCHEMA_TABLE_FORMAT}\nid INT IDENTITY"
    )
    make_dbspec_file(tmp_path, "This is not a dbspec file", ".txt")
    db = load_database(tmp_path)

    assert len(db.tables) == 1


def test_valid_directory_ignore_non_regular_files(tmp_path: Path) -> None:
    """Skip non-regular files."""
    make_dbspec_file(
        tmp_path, f"TABLE {VALID_SCHEMA_TABLE_FORMAT}\nid INT IDENTITY"
    )
    os.mkfifo(tmp_path / "pipe.dbspec")
    db = load_database(tmp_path)

    assert len(db.tables) == 1


def test_invalid_directory_walk(tmp_path: Path) -> None:
    """Reraise directory-traversal OSError as DBSpecLoadError."""
    restricted_dir = tmp_path / "restricted"
    restricted_dir.mkdir()
    make_dbspec_file(
        restricted_dir, f"TABLE {VALID_SCHEMA_TABLE_FORMAT}\nid INT IDENTITY"
    )

    restricted_dir.chmod(0o000)
    try:
        reject(restricted_dir, error_info=MSG_DIRECTORY_TRAVERSAL)
    finally:
        restricted_dir.chmod(0o755)


# -----------------------
# Directory-walk symlinks
# -----------------------
@parametrize_cases(
    "symlink_policy",
    (SymlinkPolicy.FOLLOW, "follow"),
    (SymlinkPolicy.SKIP, "skip"),
    (SymlinkPolicy.RAISE, "raise"),
)
def test_walk_file_symlink(
    tmp_path: Path, symlink_policy: SymlinkPolicy
) -> None:
    """Handle file symlink during a walk, based on policy."""
    # create actual directory to be walked
    actual_dir = tmp_path / "actual"
    actual_dir.mkdir()
    make_dbspec_file(actual_dir, "TABLE dbo.table1\nid INT IDENTITY")

    # create external file to be linked
    external_file = make_dbspec_file(
        tmp_path, "TABLE dbo.table2\nid INT IDENTITY"
    )

    # create symlink to external file inside actual directory
    symlink_file = actual_dir / "link_to_external"
    symlink_file.symlink_to(external_file)

    if symlink_policy == SymlinkPolicy.RAISE:
        reject(
            actual_dir,
            error_info=MSG_SYMLINK_ENCOUNTERED.format(
                path=repr(symlink_file.stem)
            ),
        )
    else:
        db = load_database(actual_dir, symlink_policy)

        if symlink_policy == SymlinkPolicy.FOLLOW:
            assert len(db.tables) == 2
        else:
            assert len(db.tables) == 1


@parametrize_cases(
    "symlink_policy",
    (SymlinkPolicy.FOLLOW, "follow"),
    (SymlinkPolicy.SKIP, "skip"),
    (SymlinkPolicy.RAISE, "raise"),
)
def test_walk_directory_symlink(
    tmp_path: Path, symlink_policy: SymlinkPolicy
) -> None:
    """Handle directory symlink during a walk, based on policy."""
    # create actual directory to be walked
    actual_dir = tmp_path / "actual"
    actual_dir.mkdir()
    make_dbspec_file(actual_dir, "TABLE dbo.table1\nid INT IDENTITY")

    # create external directory to be linked
    external_dir = tmp_path / "external"
    external_dir.mkdir()
    make_dbspec_file(external_dir, "TABLE dbo.table2\nid INT IDENTITY")

    # create symlink to external directory inside actual directory
    symlink_dir = actual_dir / "link_to_external"
    symlink_dir.symlink_to(external_dir, target_is_directory=True)

    if symlink_policy == SymlinkPolicy.RAISE:
        reject(
            actual_dir,
            error_info=MSG_SYMLINK_ENCOUNTERED.format(
                path=repr(symlink_dir.stem)
            ),
        )
    else:
        db = load_database(actual_dir, symlink_policy)

        if symlink_policy == SymlinkPolicy.FOLLOW:
            assert len(db.tables) == 2
        else:
            assert len(db.tables) == 1


def test_valid_symlink_cycle(tmp_path: Path) -> None:
    """Handle symlink cycles gracefully."""
    dir1 = tmp_path / "dir1"
    dir1.mkdir()
    make_dbspec_file(dir1, "TABLE dbo.table1\nid INT IDENTITY")

    dir2 = tmp_path / "dir2"
    dir2.mkdir()
    make_dbspec_file(dir2, "TABLE dbo.table2\nid INT IDENTITY")

    link_in_dir1 = dir1 / "link_to_dir2"
    link_in_dir1.symlink_to(dir2)

    link_in_dir2 = dir2 / "link_to_dir1"
    link_in_dir2.symlink_to(dir1)

    # Should not get stuck in infinite loop
    db = load_database(dir1, SymlinkPolicy.FOLLOW)

    assert len(db.tables) == 2


# -----------
# Other paths
# -----------
def test_invalid_other_path(tmp_path: Path) -> None:
    """Reject a non-file, non-directory path."""
    path = tmp_path / "pipe.dbspec"
    os.mkfifo(path)

    reject(
        path,
        error_info=MSG_PATH_NOT_FILE_OR_DIRECTORY.format(path=repr(str(path))),
    )


# -----------------
# File-level errors
# -----------------
def test_invalid_no_dbspec_files(tmp_path: Path) -> None:
    """Reject a directory containing no .dbspec files."""
    make_dbspec_file(tmp_path, "This is not a dbspec file", ".txt")

    reject(tmp_path, error_info=MSG_NO_DBSPEC_FILES)


def test_invalid_single_file_error(tmp_path: Path) -> None:
    """Collect errors from a single file."""
    file_path = make_dbspec_file(tmp_path, "")

    reject(file_path, error_info=1)


def test_invalid_directory_file_errors(tmp_path: Path) -> None:
    """Collect errors from multiple files."""
    make_dbspec_file(tmp_path, "")
    make_dbspec_file(tmp_path, "UNKNOWN", ".txt")
    make_dbspec_file(tmp_path, "TABLE")
    make_dbspec_file(tmp_path, "TABLE dbo.valid\nid INT IDENTITY")
    make_dbspec_file(tmp_path, "TABLE dbo.invalid")

    reject(tmp_path, error_info=3)


# --------------------
# Pre-build validation
# --------------------
def test_invalid_duplicate_table_definition(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reject duplicate table definitions from multiple files."""
    monkeypatch.setattr(
        Database,
        "add_table",
        lambda _, __: pytest.fail(
            "Database.add_table() called with validation errors"
        ),
    )

    make_dbspec_file(tmp_path, "TABLE dbo.test\nid INT IDENTITY")
    make_dbspec_file(tmp_path, "TABLE dbo.test\nid INT IDENTITY")

    make_dbspec_file(tmp_path, "TABLE dbo.other\nid INT IDENTITY")
    make_dbspec_file(tmp_path, "TABLE dbo.other\nid INT IDENTITY")

    try:
        reject(
            tmp_path,
            error_info=[
                MSG_DUPLICATE_TABLE.format(table=repr("dbo.test")),
                MSG_DUPLICATE_TABLE.format(table=repr("dbo.other")),
            ],
        )
    except AssertionError:
        reject(
            tmp_path,
            error_info=[
                MSG_DUPLICATE_TABLE.format(table=repr("dbo.other")),
                MSG_DUPLICATE_TABLE.format(table=repr("dbo.test")),
            ],
        )


# -----------------
# Database building
# -----------------
@pytest.mark.skip(reason="Building does not currently produce errors")
def test_invalid_build_errors(tmp_path: Path) -> None:
    """Collect database-build errors."""


# ---------------------
# Post-build validation
# ---------------------
def test_invalid_database_validation_foreign_keys(tmp_path: Path) -> None:
    """Report foreign-key validation errors."""
    make_dbspec_file(tmp_path, "TABLE dbo.target\nid INT IDENTITY")
    make_dbspec_file(
        tmp_path,
        "TABLE dbo.source\n"
        "target_id VARCHAR(20) NOT NULL\n"
        "missing_table INT NOT NULL\n"
        "missing_column INT NOT NULL\n"
        "@@ KEYS\n"
        "FOREIGN KEY missing_table REFERENCES dbo.missing(id)\n"
        "FOREIGN KEY target_id, missing_column REFERENCES dbo.target(id, missing)\n"  # noqa: E501
        "FOREIGN KEY target_id REFERENCES dbo.target(id)",
    )

    reject(
        tmp_path,
        error_info=[
            MSG_FK_REF_TABLE_MISSING.format(table=repr("dbo.missing")),
            MSG_FK_REF_COLS_MISSING.format(
                columns=repr("missing"), table=repr("dbo.target")
            ),
            MSG_FK_REF_NOT_PK_OR_UQ.format(
                columns=repr("id"), table=repr("dbo.target")
            ),
            MSG_FK_REF_DATATYPE_MISMATCH.format(
                col_name=repr("target_id"),
                ref_name=repr("id"),
                col_type=repr("VARCHAR(20)"),
                ref_type=repr("INT"),
            ),
        ],
    )


def test_valid_database_validation(tmp_path: Path) -> None:
    """Successfully load database with valid foreign key references."""
    make_dbspec_file(
        tmp_path,
        "TABLE dbo.target\n"
        "id INT IDENTITY\n"
        "name VARCHAR(50) NOT NULL\n"
        "@@ KEYS\n"
        "PRIMARY KEY id\n"
        "UNIQUE name",
    )
    make_dbspec_file(
        tmp_path,
        "TABLE dbo.source\n"
        "target_id INT IDENTITY\n"
        "target_name VARCHAR(50) NOT NULL\n"
        "@@ KEYS\n"
        "FOREIGN KEY target_id REFERENCES dbo.target(id)\n"
        "FOREIGN KEY target_name REFERENCES dbo.target(name)",
    )
    db = load_database(tmp_path)

    assert len(db.tables) == 2

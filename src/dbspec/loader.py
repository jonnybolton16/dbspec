"""DBSpec loader utilities.

Utilities for loading DBSpec files. Files are discovered and read by the
loader, with their content passed to the parser.
"""

from collections import defaultdict
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from dbspec.base import DBSpecFileModel
from dbspec.diagnostics import (
    DatabaseLoadDiagnostic,
    DBFileDiagnostic,
    DBModelDiagnostic,
    FileDiagnostic,
    FileLocation,
)
from dbspec.errors import DBSpecFileError, DBSpecLoadError, DBSpecModelError
from dbspec.models import Database, Table, TableName
from dbspec.parser import parse_dbspec_file


@dataclass(frozen=True)
class LoadedFile[T: DBSpecFileModel]:
    """A DBSpec-file path and its associated model object."""

    display_path: Path
    model: T


class SymlinkPolicy(StrEnum):
    """Symlink-handling policies.

    For symlinks encountered during directory traversal.

    FOLLOW: Resolve and follow symlinks.
    RAISE: Raise an error.
    SKIP: Ignore symlinks and continue traversal.
    """

    FOLLOW = "follow"
    RAISE = "raise"
    SKIP = "skip"


def _quote(path: Path) -> str:
    """Quote a path for error messages."""
    return repr(str(path))


def _reraise_walk_error(e: OSError) -> None:
    """Reraise a directory-traversal OSError as a DBSpecLoadError."""
    msg = f"Error traversing directory: {e}"
    raise DBSpecLoadError(msg) from e


def _resolve_or_raise(path: Path) -> Path:
    """Resolve a path, or raise if it cannot be resolved.

    Use a bespoke error message for a dangling symlink.

    Raises:
      DBSpecLoadError: If the path cannot be resolved.
    """
    try:
        return path.resolve(strict=True)
    except OSError as e:
        if isinstance(e, FileNotFoundError) and path.is_symlink():
            detail = f"symlink target {_quote(path.readlink())} not found"
        else:
            detail = str(e)
        msg = f"Could not resolve path {_quote(path)}: {detail}"
        raise DBSpecLoadError(msg) from e


def load_database(
    path: str | Path, symlink_policy: SymlinkPolicy = SymlinkPolicy.RAISE
) -> Database:
    """Load DBSpec files from the given path into a database model.

    If `path` is a single file, it must have a `.dbspec` extension.

    If `path` is a directory, all `.dbspec` files below it are loaded.

    If `path` is a symlink, it is always followed, with its target
    loaded. However, symlinks encountered during directory traversal are
    not necessarily followed; `symlink_policy` determines how they are
    handled.

    If file-level errors are encountered, loading continues for the
    remaining files, and all errors are collected and raised together.

    Raises:
      DBSpecLoadError: If
       - the path does not exist, or cannot be resolved or traversed
       - no DBSpec files are found at the path
       - one or more DBSpec files cannot be processed
       - database-level validation or construction fails
    """
    # convert str path to Path, if necessary
    path = Path(path)

    # handle missing paths, and resolve explicitly-specified symlinks
    requested_path = path
    path = _resolve_or_raise(requested_path)

    # initialise file and error collections
    files: list[LoadedFile[DBSpecFileModel]] = []
    errors: list[DatabaseLoadDiagnostic] = []

    def collect_file(filepath: Path, display_path: Path) -> None:
        try:
            files.append(LoadedFile(display_path, parse_dbspec_file(filepath)))
        except DBSpecFileError as e:
            errors.append(DBFileDiagnostic(display_path, e.errors))

    # handle single file
    if path.is_file():
        if path.suffix != ".dbspec":
            msg = f"Not a .dbspec file: {_quote(requested_path)}"
            raise DBSpecLoadError(msg)
        collect_file(path, requested_path)

    # handle directory
    elif path.is_dir():
        visited_dirs: set[Path] = set()
        for dirpath, subdirs, filenames in path.walk(
            on_error=_reraise_walk_error,
            follow_symlinks=symlink_policy == SymlinkPolicy.FOLLOW,
        ):
            # handle infinite directory symlink recursion
            if symlink_policy == SymlinkPolicy.FOLLOW:
                # get a single canonical directory path in case we've
                # already reached this directory from a different source
                resolved_dirpath = _resolve_or_raise(dirpath)

                # skip directories we've already visited
                if resolved_dirpath in visited_dirs:
                    subdirs.clear()  # skip subdirectories
                    continue  # skip files
                visited_dirs.add(resolved_dirpath)

            # process each file in the directory
            for filename in filenames:
                filepath = dirpath / filename
                display_path = filepath.relative_to(path)

                # handle unresolved file symlinks
                if filepath.is_symlink():
                    if symlink_policy == SymlinkPolicy.FOLLOW:
                        # resolve the symlink, skipping if not a file
                        filepath = _resolve_or_raise(filepath)
                    elif symlink_policy == SymlinkPolicy.RAISE:
                        # raise
                        msg = (
                            "Symlink encountered while traversing "
                            f"directory: {_quote(display_path)}"
                        )
                        raise DBSpecLoadError(msg)
                    elif symlink_policy == SymlinkPolicy.SKIP:
                        # skip the symlink
                        continue

                # skip non-.dbspec files, and other non-regular files
                if filepath.is_file() and filepath.suffix == ".dbspec":
                    collect_file(filepath, display_path)

    # handle neither
    else:
        msg = f"Path is not a file or directory: {_quote(path)}"
        raise DBSpecLoadError(msg)

    # raise file-level errors before carrying out db-level validation
    if errors:
        raise DBSpecLoadError(errors)
    if not files:
        msg = "No .dbspec files found"
        raise DBSpecLoadError(msg)

    # pre-build db-level validation:
    #  no duplicate tables
    tables_by_name: defaultdict[TableName, list[Path]] = defaultdict(list)
    for file in files:
        if isinstance(file.model, Table):
            tables_by_name[file.model.identifier].append(file.display_path)
    for table_name, display_paths in tables_by_name.items():
        if len(display_paths) > 1:
            errors.append(
                DBModelDiagnostic(
                    f"Duplicate table definition for {str(table_name)!r}",
                    map(FileLocation, display_paths),
                )
            )

    # raise pre-build validation errors before building the database
    if errors:
        raise DBSpecLoadError(errors)

    # build database
    database = Database()
    for file in files:
        if isinstance(file.model, Table):
            try:
                database.add_table(file.model)
            except DBSpecModelError as e:
                errors.append(
                    DBFileDiagnostic(file.display_path, FileDiagnostic(str(e)))
                )
        else:
            msg = (
                "Database loading not implemented "
                f"for {type(file.model).__name__}"
            )
            raise NotImplementedError(msg)

    # raise errors collected during database build
    if errors:
        raise DBSpecLoadError(errors)

    # carry out post-build db-level validation
    try:
        database.validate()
    except DBSpecModelError as e:
        raise DBSpecLoadError(map(convert_model_to_location, e.errors)) from e

    return database

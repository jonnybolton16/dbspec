"""DBSpec command-line interface tests."""

from collections.abc import Iterable
from pathlib import Path
from shutil import which
from subprocess import CompletedProcess, run

from tests.utils import (
    VALID_SCHEMA_TABLE_FORMAT,
    make_dbspec_file,
    parametrize_cases,
)

# --------------
# Error messages
# --------------
MSG_DBSPEC_HELP = (
    "DBSpec command-line interface (CLI).",
    "positional arguments:",
    "{check,diff,apply}",
    "options:",
    "-h, --help",
)
MSG_COMMAND_INVALID = "dbspec: error: argument command: invalid choice: {cmd}"
MSG_CHECK_HELP = "DBSpec check: parse and validate DBSpec files"
MSG_DIFF_HELP = "DBSpec diff: compare DBSpec files to current SQL schema"
MSG_APPLY_HELP = "DBSpec apply: apply DBSpec file changes to SQL"
MSG_COMMAND_ARGS = (
    "positional arguments:",
    "path",
    "options:",
    "-h, --help",
    "symlink handling:",
    "symlinks found during directory traversal cause an error by default.",
    "--follow-symlinks",
    "--skip-symlinks",
)
MSG_COMMAND_HELP = {
    "check": (MSG_CHECK_HELP, *MSG_COMMAND_ARGS),
    "diff": (MSG_DIFF_HELP, *MSG_COMMAND_ARGS),
    "apply": (MSG_APPLY_HELP, *MSG_COMMAND_ARGS),
}
MSG_ARGS_INVALID = "dbspec: error: unrecognized arguments: {args}"
MSG_SYMLINK_OPTIONS_CONFLICTING = (
    "dbspec {cmd}: error: argument --{second}-symlinks: "
    "not allowed with argument --{first}-symlinks"
)
MSG_NOT_YET_IMPLEMENTED = "dbspec {cmd}: not yet implemented"
MSG_SYMLINK_ENCOUNTERED = (
    "Symlink encountered while traversing directory: {path}"
)
MSG_CHECK_SUCCESS = "DBSpec check successful!\n{table_count} tables found"


# --------------------
# CLI helper functions
# --------------------
DBSPEC_EXECUTABLE = which("dbspec")
if DBSPEC_EXECUTABLE is None:
    message = "dbspec not found on PATH"
    raise RuntimeError(message)


def run_cli(*args: str) -> CompletedProcess[str]:
    """Run the CLI entry point in a separate process."""
    return run(  # noqa: S603
        [DBSPEC_EXECUTABLE, *args], capture_output=True, check=False, text=True
    )


def reject(*args: str, text: str | Iterable[str], code: int = 2) -> None:
    """Reject a failing CLI invocation with the expected output."""
    result = run_cli(*args)
    text = (text,) if isinstance(text, str) else text
    text = tuple(fragment for fragment in text if fragment.strip())

    assert result.returncode == code
    assert result.stdout == ""
    if not text:
        assert result.stderr == ""
    for fragment in text:
        assert fragment in result.stderr


def accept(*args: str, text: str | Iterable[str]) -> None:
    """Accept a successful CLI invocation with the expected output."""
    result = run_cli(*args)
    text = (text,) if isinstance(text, str) else text
    text = tuple(fragment for fragment in text if fragment.strip())

    assert result.returncode == 0
    if not text:
        assert result.stdout == ""
    for fragment in text:
        assert fragment in result.stdout
    assert result.stderr == ""


# ----------------
# Argument parsing
# ----------------
def test_invalid_missing_command() -> None:
    """Show help message on stderr when no command passed."""
    reject(text=MSG_DBSPEC_HELP)


@parametrize_cases(
    "help_arg",
    ("-h", "short"),
    ("--help", "long"),
)  # fmt: skip
def test_valid_dbspec_help(help_arg: str) -> None:
    """Show help message on stdout when requested."""
    accept(help_arg, text=MSG_DBSPEC_HELP)


def test_invalid_unknown_command() -> None:
    """Reject an unknown command."""
    reject("unknown", text=MSG_COMMAND_INVALID.format(cmd=repr("unknown")))


@parametrize_cases(
    "cmd",
    ("check", "check"),
    ("diff", "diff"),
    ("apply", "apply"),
)  # fmt: skip
def test_invalid_missing_path(cmd: str) -> None:
    """Show command-specific help message when no path passed."""
    reject(cmd, text=MSG_COMMAND_HELP[cmd])


@parametrize_cases(
    "cmd",
    ("check", "check"),
    ("diff", "diff"),
    ("apply", "apply"),
)  # fmt: skip
@parametrize_cases(
    "help_arg",
    ("-h", "short"),
    ("--help", "long"),
)  # fmt: skip
def test_valid_command_help(cmd: str, help_arg: str) -> None:
    """Show command-specific help message on stdout when requested."""
    accept(cmd, help_arg, text=MSG_COMMAND_HELP[cmd])


@parametrize_cases(
    "cmd",
    ("check", "check"),
    ("diff", "diff"),
    ("apply", "apply"),
)  # fmt: skip
def test_invalid_unknown_options(cmd: str) -> None:
    """Reject unknown options."""
    reject(
        cmd,
        "-f",
        "-s",
        "--fo",
        "--sk",
        "--unknown",
        text=MSG_ARGS_INVALID.format(args="-f -s --fo --sk --unknown"),
    )


@parametrize_cases(
    "cmd",
    ("check", "check"),
    ("diff", "diff"),
    ("apply", "apply"),
)  # fmt: skip
def test_invalid_extra_args(cmd: str) -> None:
    """Reject additional arguments."""
    reject(
        cmd,
        "path",
        "extra",
        "--unknown",
        text=MSG_ARGS_INVALID.format(args="extra --unknown"),
    )


@parametrize_cases(
    "cmd",
    ("check", "check"),
    ("diff", "diff"),
    ("apply", "apply"),
)  # fmt: skip
def test_invalid_conflicting_symlink_options(cmd: str) -> None:
    """Reject mutually exclusive symlink options."""
    reject(
        cmd,
        "path",
        "--follow-symlinks",
        "--skip-symlinks",
        text=MSG_SYMLINK_OPTIONS_CONFLICTING.format(
            cmd=cmd, first="follow", second="skip"
        ),
    )
    reject(
        cmd,
        "path",
        "--skip-symlinks",
        "--follow-symlinks",
        text=MSG_SYMLINK_OPTIONS_CONFLICTING.format(
            cmd=cmd, first="skip", second="follow"
        ),
    )


# ----------------------------
# Not-yet-implemented commands
# ----------------------------
@parametrize_cases(
    "cmd",
    ("diff", "diff"),
    ("apply", "apply"),
)  # fmt: skip
def test_invalid_not_yet_implemented_command(cmd: str) -> None:
    """Report that diff and apply are not yet implemented."""
    reject(cmd, "path", text=MSG_NOT_YET_IMPLEMENTED.format(cmd=cmd), code=1)


# -------------
# Check command
# -------------
def test_valid_check_single_file(tmp_path: Path) -> None:
    """Check a single .dbspec file."""
    file_path = make_dbspec_file(
        tmp_path, f"TABLE {VALID_SCHEMA_TABLE_FORMAT}\nid INT IDENTITY"
    )

    accept(
        "check", str(file_path), text=MSG_CHECK_SUCCESS.format(table_count=1)
    )


def test_valid_check_directory(tmp_path: Path) -> None:
    """Check a directory containing multiple .dbspec files."""
    make_dbspec_file(tmp_path, "TABLE dbo.table1\nid INT IDENTITY")
    make_dbspec_file(tmp_path, "TABLE dbo.table2\nid INT IDENTITY")

    accept(
        "check", str(tmp_path), text=MSG_CHECK_SUCCESS.format(table_count=2)
    )


def test_invalid_check_missing_path(tmp_path: Path) -> None:
    """Report a missing-path error on stderr."""
    path = str(tmp_path / "missing")

    reject("check", path, text=f"Could not resolve path {path!r}", code=1)


def test_invalid_check_parse_error(tmp_path: Path) -> None:
    """Report a parsing error on stderr."""
    file_path = make_dbspec_file(tmp_path, "")

    reject(
        "check",
        str(file_path),
        text="No non-blank, non-comment lines found",
        code=1,
    )


@parametrize_cases(
    "symlink_arg",
    (None, "default-raise"),
    ("--follow-symlinks", "follow"),
    ("--skip-symlinks", "skip"),
)
def test_check_symlink_policy(tmp_path: Path, symlink_arg: str | None) -> None:
    """Apply the selected symlink policy."""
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

    if symlink_arg is None:
        reject(
            "check",
            str(actual_dir),
            text=MSG_SYMLINK_ENCOUNTERED.format(path=repr(symlink_file.stem)),
            code=1,
        )
    else:
        accept(
            "check",
            symlink_arg,
            str(actual_dir),
            text=MSG_CHECK_SUCCESS.format(
                table_count=2 if symlink_arg == "--follow-symlinks" else 1
            ),
        )

"""DBSpec command-line interface (CLI)."""

from argparse import ArgumentParser
from sys import stderr

from dbspec.errors import DBSpecLoadError
from dbspec.loader import SymlinkPolicy, load_database


def _build_parser() -> tuple[ArgumentParser, dict[str, ArgumentParser]]:
    """Build the argument parser for the DBSpec CLI."""
    # root parser; this should be parsed / help-printed
    root_parser = ArgumentParser(description=__doc__)

    # shared parser; this should be attached to all command subparsers
    shared = ArgumentParser(add_help=False)

    # shared "path" argument
    shared.add_argument("path", nargs="?", help="path to file or directory")

    # shared mutually-exclusive "--follow|skip-symlinks" arguments
    symlink_group = shared.add_argument_group(
        "symlink handling",
        "symlinks found during directory traversal cause an error by default.",
    )
    symlink_options = symlink_group.add_mutually_exclusive_group()
    for arg, const_val, help_text in (
        ("--follow-symlinks", "follow", "follow symlinks"),
        ("--skip-symlinks", "skip", "skip symlinks"),
    ):
        symlink_options.add_argument(
            arg,
            dest="symlink_policy",
            action="store_const",
            const=SymlinkPolicy(const_val),
            help=f"{help_text} found during directory traversal",
        )
    shared.set_defaults(symlink_policy=SymlinkPolicy.RAISE)

    # command subparsers
    commands = root_parser.add_subparsers(dest="command")
    command_parsers = {
        cmd: commands.add_parser(
            cmd,
            help=help_text,
            description=f"DBSpec {cmd}: {help_text}",
            parents=[shared],
            allow_abbrev=False,
        )
        for cmd, help_text in (
            ("check", "parse and validate DBSpec files"),
            ("diff", "compare DBSpec files to current SQL schema"),
            ("apply", "apply DBSpec file changes to SQL"),
        )
    }

    return root_parser, command_parsers


def _error(message: str) -> int:
    """Print an error message to stderr, and return error code 1."""
    print(message, file=stderr)
    return 1


def main() -> int:
    """Run the DBSpec CLI."""
    root_parser, command_parsers = _build_parser()
    args = root_parser.parse_args()

    # error and show root help if no command provided
    # argparse error convention: print to stderr and return error code 2
    if args.command is None:
        root_parser.print_help(file=stderr)
        return 2

    # error and show command help if no path provided
    if args.path is None:
        command_parsers[args.command].print_help(file=stderr)
        return 2

    # handle not-yet-implemented commands
    if args.command in ("diff", "apply"):
        return _error(f"dbspec {args.command}: not yet implemented")

    if args.command == "check":
        try:
            db = load_database(args.path, args.symlink_policy)
        except DBSpecLoadError as e:
            s = "" if e.count == 1 else "S"
            msg = f"!!! DBSPEC CHECK FAILED WITH {e.count} ERROR{s} !!!"
            return _error("\n\n".join((msg, str(e), msg)))
        print(f"DBSpec check successful!\n{len(db.tables)} tables found")
        return 0

    return _error(f"dbspec: unhandled command {args.command!r}")

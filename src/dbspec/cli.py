"""DBSpec command-line interface (CLI)."""

from argparse import ArgumentParser
from sys import stderr


def _build_parser() -> tuple[ArgumentParser, dict[str, ArgumentParser]]:
    """Build the argument parser for the DBSpec CLI."""
    # root parser; this should be parsed / help-printed
    root_parser = ArgumentParser(description=__doc__)

    # shared parser; this should be attached to all command subparsers
    shared = ArgumentParser(add_help=False)

    # shared "path" argument
    shared.add_argument("path", nargs="?", help="path to file or directory")

    # command subparsers
    commands = root_parser.add_subparsers(dest="command")
    command_parsers = {
        cmd: commands.add_parser(
            cmd,
            help=help_text,
            description=f"DBSpec {cmd}: {help_text}",
            parents=[shared],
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

    return _error(f"DBSpec CLI in development: {args.__dict__}")

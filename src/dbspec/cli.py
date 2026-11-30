"""DBSpec command-line interface (CLI)."""

from argparse import ArgumentParser
from sys import stderr


def _build_parser() -> ArgumentParser:
    """Build the argument parser for the DBSpec CLI."""
    # root parser; this should be parsed / help-printed
    return ArgumentParser(description=__doc__)


def _error(message: str) -> int:
    """Print an error message to stderr, and return error code 1."""
    print(message, file=stderr)
    return 1


def main() -> int:
    """Run the DBSpec CLI."""
    root_parser = _build_parser()
    args = root_parser.parse_args()

    root_parser.print_help(file=stderr)

    return _error(f"DBSpec CLI in development: {args.__dict__}")

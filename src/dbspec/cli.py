"""DBSpec command-line interface (CLI)."""

from sys import stderr


def _error(message: str) -> int:
    """Print an error message to stderr, and return error code 1."""
    print(message, file=stderr)
    return 1


def main() -> int:
    """Run the DBSpec CLI."""
    return _error("DBSpec CLI in development.")

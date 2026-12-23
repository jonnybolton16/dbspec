"""DBSpec parser utilities.

Utilities for parsing DBSpec file content into database schema model
objects. Files are discovered and read by the loader, with their content
passed to the parser.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import chain
from pathlib import Path
import re

from dbspec.base import DBSpecFileModel
from dbspec.diagnostics import FileDiagnostic
from dbspec.errors import DBSpecFileError, DBSpecModelError, DBSpecParseError
from dbspec.identifiers import BRACKETED_IDENTIFIER, VALID_IDENTIFIER
from dbspec.models import (
    Column,
    ForeignKey,
    Identity,
    Key,
    PrimaryKey,
    ReferentialAction,
    Table,
    TableName,
    UniqueKey,
)

# in a CSV identifier list, at least one valid identifier
# is required; any others must be comma-separated
CSV_IDENTIFIER_LIST = rf"{VALID_IDENTIFIER}(?:\s*,\s*{VALID_IDENTIFIER})*"

VALID_SCHEMA_TABLE = rf"({VALID_IDENTIFIER})\.({VALID_IDENTIFIER})"

FOREIGN_KEY_ACTION = r"(?:CASCADE|NO\s+ACTION|SET\s+DEFAULT|SET\s+NULL)"


@dataclass(frozen=True)
class DBSpecLine:
    """A single line in a DBSpec file, with its line number and text."""

    line_no: int
    text: str


@dataclass(frozen=True)
class ParsedDeclaration[T]:
    """A DBSpec declaration line and its associated model object."""

    line_no: int
    model: T


def _extract_fullmatch_groups(
    pattern: str, value: str, msg: str, *, flags: re.RegexFlag = re.NOFLAG
) -> tuple[str | None, ...]:
    """Extract fullmatch groups from a regex pattern.

    Given a regex pattern containing capturing groups, validate that the
    pattern matches the entire value. If so, return a tuple of the
    captures groups; otherwise, raise `DBSpecParseError`.

    Args:
      pattern: The regex pattern to match, containing the capturing
        groups to be extracted.
      value: The string to match against the pattern.
      msg: The error message to raise if the match fails.
      flags: Optional regex flags.

    Returns:
      A tuple containing the matched groups, with length equal to the
        number of capturing groups in the pattern.

    Raises:
      DBSpecParseError: If the provided value does not fully match the
        expected pattern.
    """
    match = re.fullmatch(pattern, value, flags=flags)
    if match is None:
        raise DBSpecParseError(msg)
    return match.groups()


def _parse_csv_identifier_list(value: str, name: str) -> tuple[str, ...]:
    """Parse a comma-separated list of identifiers.

    Args:
      value: The comma-separated list of identifiers to parse.
      name: The name of the list being parsed, used in error messages.

    Returns:
      A tuple of individual identifiers extracted from the input value.

    Raises:
      DBSpecParseError: If the provided value is not a valid comma-
        separated list of valid identifiers.
    """
    # match either a bare or parenthesized list
    groups = _extract_fullmatch_groups(
        rf"(?:({CSV_IDENTIFIER_LIST})|\(\s*({CSV_IDENTIFIER_LIST})\s*\))",
        value,
        f"Invalid {name}: {value!r}",
        flags=re.IGNORECASE,
    )
    identifier_list = groups[0] or groups[1]

    return tuple(
        re.findall(VALID_IDENTIFIER, identifier_list, flags=re.IGNORECASE)
    )


def _unrecognized_category_error(
    category_line: DBSpecLine, next_category_line: DBSpecLine | None = None
) -> FileDiagnostic:
    """Return a file diagnostic for an unrecognized category.

    The interval
      `[category_line.line_no + 1, next_category_line.line_no - 1]`
    represents the skipped lines making up the unrecognized category. A
    `next_category_line` of `None` indicates that the unrecognized
    category extends to the end of the file.

    Args:
      category_line: The line containing the unrecognized category.
      next_category_line: The line containing the next category, if any.

    Returns:
      A `FileDiagnostic` detailing the unrecognized category, and the
        skipped lines, if any.
    """
    category = category_line.text.removeprefix("@@").strip()

    start = category_line.line_no + 1
    end = (
        float("inf")
        if next_category_line is None
        else next_category_line.line_no - 1
    )
    skip_range = (
        ""
        if end < start
        else "; skipped "
        + (
            f"line {start}"
            if start == end
            else f"lines {start} to end"
            if end == float("inf")
            else f"lines {start} to {end}"
        )
    )

    return FileDiagnostic(
        f"Unrecognized category: {category!r}{skip_range}",
        line_numbers=category_line.line_no,
    )


def parse_table_file(lines: Iterable[DBSpecLine]) -> Table:
    """Parse the contents of a DBSpec file defining a table.

    See `docs/grammar.md#tables` for the expected syntax.
    """
    # initialise model and error collections
    table: Table | None = None
    columns: defaultdict[str, list[ParsedDeclaration[Column]]] = defaultdict(
        list
    )
    keys: defaultdict[type[Key], list[ParsedDeclaration[Key]]] = defaultdict(
        list
    )
    parse_errors: list[FileDiagnostic] = []
    model_errors: list[FileDiagnostic] = []

    # helpers for parsing and collecting declarations
    def collect_column(line: DBSpecLine) -> None:
        column = parse_column_declaration(line.text)
        columns[column.name].append(ParsedDeclaration(line.line_no, column))

    def collect_key(line: DBSpecLine) -> None:
        key = parse_key_declaration(line.text)
        keys[type(key)].append(ParsedDeclaration(line.line_no, key))

    # category pattern-to-collector mapping
    # and unknown-category line tracker
    category_functions = [("COLUMNS", collect_column), ("KEYS", collect_key)]
    unknown_category_line: DBSpecLine | None = None

    # separate the first line containing the table declaration
    first_line, *lines = lines

    # attempt to parse the table declaration
    try:
        table = parse_table_declaration(first_line.text)
    except DBSpecParseError as e:
        parse_errors.append(
            FileDiagnostic(str(e), line_numbers=first_line.line_no)
        )
    except DBSpecModelError as e:
        model_errors.append(
            FileDiagnostic(str(e), line_numbers=first_line.line_no)
        )

    # attempt to parse the remaining lines
    # start by parsing as column declarations, switch when
    # encountering a category switch ("@@ <CATEGORY>")
    collector = collect_column
    for line in lines:
        # handle a category switch
        if line.text.startswith("@@"):
            # collect the error from a previous unrecognized category,
            # if applicable, now that we know when that category ends
            if unknown_category_line is not None:
                parse_errors.append(
                    _unrecognized_category_error(unknown_category_line, line)
                )
                unknown_category_line = None

            # parse the category and reset the collector function
            for pattern, function in category_functions:
                if re.fullmatch(
                    rf"@@\s*{pattern}", line.text, flags=re.IGNORECASE
                ):
                    collector = function
                    # stop checking other patterns once a match is found
                    break

            # handle an unknown category (if the loop was not broken);
            # unset the collector so the following lines are skipped
            # store the unknown category line for later error reporting
            else:
                collector = None
                unknown_category_line = line

            # don't attempt to parse the category line as a declaration
            continue

        # if we are currently in an unknown category,
        # skip lines until the next category is reached
        if unknown_category_line is not None:
            continue

        # attempt to parse the line using the current category collector
        try:
            collector(line)
        except DBSpecParseError as e:
            parse_errors.append(
                FileDiagnostic(str(e), line_numbers=line.line_no)
            )
        except DBSpecModelError as e:
            model_errors.append(
                FileDiagnostic(str(e), line_numbers=line.line_no)
            )

    # after parsing all lines, we may still be in
    # an unknown category, so collect its error
    if unknown_category_line is not None:
        parse_errors.append(
            _unrecognized_category_error(unknown_category_line)
        )

    # raise line-level errors before carrying out file-level validation
    if parse_errors or model_errors:
        raise DBSpecFileError(parse_errors + model_errors)

    # file-level validation:
    #  at least one column
    #  no duplicate columns
    #  at most one identity column
    #  at most one primary key
    if not columns:
        model_errors.append(
            FileDiagnostic("Table files must contain at least one column")
        )
    for column, items in columns.items():
        if len(items) > 1:
            model_errors.append(
                FileDiagnostic(
                    f"Duplicate column: {column!r}",
                    line_numbers=(item.line_no for item in items),
                )
            )
    if (
        len(
            identity_columns := [
                item
                for item in chain.from_iterable(columns.values())
                if item.model.identity
            ]
        )
        > 1
    ):
        model_errors.append(
            FileDiagnostic(
                "Multiple identity columns declared",
                line_numbers=(item.line_no for item in identity_columns),
            )
        )
    if len(keys[PrimaryKey]) > 1:
        model_errors.append(
            FileDiagnostic(
                "Multiple primary keys declared",
                line_numbers=(item.line_no for item in keys[PrimaryKey]),
            )
        )

    # raise file-level validation errors before building the table
    if model_errors:
        raise DBSpecFileError(model_errors)

    # build table: add columns first, so keys can validate against them
    if table is None:
        msg = "Table file did not produce a table model"
        raise RuntimeError(msg)
    for declaration in chain.from_iterable(columns.values()):
        try:
            table.add_column(declaration.model)
        except DBSpecModelError as e:
            model_errors.append(
                FileDiagnostic(str(e), line_numbers=declaration.line_no)
            )
    for declaration in chain.from_iterable(keys.values()):
        try:
            table.add_key(declaration.model)
        except DBSpecModelError as e:
            model_errors.append(
                FileDiagnostic(str(e), line_numbers=declaration.line_no)
            )

    # raise errors collected during model build
    if model_errors:
        raise DBSpecFileError(model_errors)

    return table


FILE_TYPE_PARSERS = (("TABLE", parse_table_file),)


def parse_dbspec_file(path: Path) -> DBSpecFileModel:
    """Parse the contents of a DBSpec file.

    The keyword present in the first non-blank, non-comment line of the
    file identifies the DBSpec file type (e.g. table, trigger, stored
    procedure; see `docs/grammar.md`). This helper reads the file and
    dispatches its contents to the appropriate parser.

    Raises:
      DBSpecFileError: If
       - the file cannot be read
       - no content is found
       - the DBSpec file type cannot be determined or is unrecognized
       - any parse or model errors are encountered in the file (these
         are aggregated and raised together)
    """
    # attempt to read the file
    try:
        text = path.read_text()
    except (OSError, UnicodeDecodeError) as e:
        raise DBSpecFileError(str(e)) from e

    # split file into non-blank, non-comment lines with line numbers
    lines = [
        DBSpecLine(line_no, stripped)
        for line_no, line in enumerate(text.splitlines(), start=1)
        if (stripped := line.strip()) and not stripped.startswith("--")
    ]
    if not lines:
        msg = "No non-blank, non-comment lines found"
        raise DBSpecFileError(msg)

    # determine the file type from the first line
    # and dispatch to the appropriate parser
    first_line = lines[0]
    for word, file_parser in FILE_TYPE_PARSERS:
        if re.match(rf"{word}(?:\s|$)", first_line.text, flags=re.IGNORECASE):
            return file_parser(lines)

    # raise if unknown file type found
    msg = f"Unrecognized DBSpec file type: {first_line.text.split()[0]!r}"
    raise DBSpecFileError(FileDiagnostic(msg, line_numbers=first_line.line_no))


def parse_column_declaration(declaration: str) -> Column:
    """Parse a column declaration into a `Column` object.

    See `docs/columns.md` for the expected syntax.
    """
    # handle empty declaration
    declaration = declaration.strip()
    if not declaration:
        msg = "Column declaration cannot be empty"
        raise DBSpecParseError(msg)

    # mask bracketed identifiers and string literals (with
    # '' escapes), so keywords inside them are ignored;
    # replace with underscores of the same length,
    # so match positions still index into `declaration`
    masked = re.sub(
        f"{BRACKETED_IDENTIFIER}|'(?:[^']|'')*'",
        lambda m: "_" * len(m.group()),
        declaration,
    )

    # find first occurrence of each keyword, to separate
    # <column_name> <data_type> portion, and identify
    # <expression> associated with each keyword
    keyword_regexes = {
        "nullability": r"(?:NOT\s+)?NULL",
        "identity": "IDENTITY",
        "default": "DEFAULT",
    }
    keyword_matches = {
        keyword: re.search(rf"(?<!\S){regex}\b", masked, flags=re.IGNORECASE)
        for keyword, regex in keyword_regexes.items()
    }
    has = {keyword: bool(match) for keyword, match in keyword_matches.items()}

    # sort keyword matches by position in declaration
    ordered_matches = sorted(
        filter(lambda item: item[1], keyword_matches.items()),
        key=lambda item: item[1].start(),
    )

    # extract <column_name> <data_type> portion
    name_type = (
        declaration[: ordered_matches[0][1].start()].strip()
        if ordered_matches
        else declaration
    )

    # extract <expression> associated with each keyword
    keyword_expressions = {
        keyword: declaration[
            match.end() : (
                ordered_matches[i + 1][1].start()
                if i + 1 < len(ordered_matches)
                else None
            )
        ].strip()
        for i, (keyword, match) in enumerate(ordered_matches)
    }

    # validate <column_name> <data_type> format,
    # allowing for bracketed <column_name>;
    # do this before validating any clauses,
    # so that missing name/type errors take precedence
    column_name, data_type = _extract_fullmatch_groups(
        rf"({VALID_IDENTIFIER})\s+(.+)",
        name_type,
        f"Missing/invalid <column_name> and/or <data_type>: {name_type!r}",
        flags=re.IGNORECASE,
    )

    # validate keyword combinations
    if not (has["nullability"] or has["identity"]):
        msg = "Missing NULL/NOT NULL or IDENTITY clause"
        raise DBSpecParseError(msg)
    if has["identity"]:
        mutually_exclusive = {
            "nullability": "NULL/NOT NULL",
            "default": "DEFAULT",
        }
        for keyword, name in mutually_exclusive.items():
            if has[keyword]:
                msg = f"IDENTITY and {name} clauses are mutually exclusive"
                raise DBSpecParseError(msg)
    if (
        has["nullability"]
        and has["default"]
        and (
            keyword_matches["default"].start()
            < keyword_matches["nullability"].start()
        )
    ):
        msg = "DEFAULT clause cannot precede NULL/NOT NULL clause"
        raise DBSpecParseError(msg)

    # validate keyword expressions
    if has["nullability"]:
        if nullability_expression := keyword_expressions["nullability"]:
            msg = (
                "Unexpected expression after NULL/NOT NULL "
                f"clause: {nullability_expression!r}"
            )
            raise DBSpecParseError(msg)
        nullable = keyword_matches["nullability"].group().upper() == "NULL"
        identity = None

    if has["identity"]:
        if identity_expression := keyword_expressions["identity"]:
            groups = _extract_fullmatch_groups(
                r"\(\s*([+-]?[0-9]+)\s*,\s*([+-]?[0-9]+)\s*\)",
                identity_expression,
                f"Invalid IDENTITY specification: {identity_expression!r}",
            )
            seed, increment = map(int, groups)
            identity = Identity(seed=seed, increment=increment)
        else:
            identity = Identity()
        nullable = False

    default_expression = keyword_expressions.get("default")
    if has["default"] and not default_expression:
        msg = "Missing DEFAULT expression"
        raise DBSpecParseError(msg)

    return Column(
        name=column_name,
        datatype=data_type,
        nullable=nullable,
        identity=identity,
        default=default_expression,
    )


def parse_key_declaration(declaration: str) -> Key:
    """Parse a key declaration into a `Key` object.

    See `docs/keys.md` for the expected syntax.
    """
    # handle empty declaration
    declaration = declaration.strip()
    if not declaration:
        msg = "Key declaration cannot be empty"
        raise DBSpecParseError(msg)

    # mask bracketed identifiers,
    # so keywords inside them are ignored;
    # replace with underscores of the same length,
    # so match positions still index into `declaration`
    declaration_masked = re.sub(
        BRACKETED_IDENTIFIER, lambda m: "_" * len(m.group()), declaration
    )

    # identify position of any key-type keywords,
    # verifying that there is only one,
    # and that it is correctly placed at the start
    keyword_regexes = {
        "primary": r"PRIMARY\s+KEY",
        "unique": "UNIQUE",
        "foreign": r"FOREIGN\s+KEY",
    }
    keyword_matches = [
        (keyword, match)
        for keyword, regex in keyword_regexes.items()
        for match in re.finditer(
            rf"(?<!\S){regex}\b", declaration_masked, flags=re.IGNORECASE
        )
    ]
    if len(keyword_matches) != 1:
        msg = (
            "Key declaration must contain exactly one "
            "occurrence of PRIMARY KEY, UNIQUE, or FOREIGN KEY"
        )
        raise DBSpecParseError(msg)
    key_type, match = keyword_matches[0]
    if match.start() != 0:
        msg = (
            "Key declaration must start with "
            "PRIMARY KEY, UNIQUE, or FOREIGN KEY"
        )
        raise DBSpecParseError(msg)

    # extract the post-key portion of the declaration
    expression = declaration[match.end() :].strip()

    # handle the identified key type
    if key_type == "primary":
        columns = _parse_csv_identifier_list(
            expression, "PRIMARY KEY <column_list>"
        )
        return PrimaryKey(columns=columns)

    if key_type == "unique":
        columns = _parse_csv_identifier_list(
            expression, "UNIQUE <column_list>"
        )
        return UniqueKey(columns=columns)

    # it must be a foreign key if we reach this point

    # extract the masked post-key portion
    expression_masked = declaration_masked[match.end() :].strip()

    # identify required REFERENCES keyword
    # don't require leading space, allow punctuation
    references_matches = list(
        re.finditer(r"\bREFERENCES\b", expression_masked, flags=re.IGNORECASE)
    )
    if len(references_matches) != 1:
        msg = (
            "Foreign key declaration must contain "
            "exactly one REFERENCES keyword"
        )
        raise DBSpecParseError(msg)
    references_match = references_matches[0]

    # split either side of REFERENCES keyword
    column_list_part = expression[: references_match.start()].strip()
    references_part = expression[references_match.end() :].strip()
    references_part_masked = expression_masked[
        references_match.end() :
    ].strip()

    # parse (local) column list part
    columns = _parse_csv_identifier_list(
        column_list_part, "FOREIGN KEY <column_list>"
    )

    # identify optional ON DELETE/UPDATE trigger clauses
    trigger_regexes = {
        "delete": r"ON\s+DELETE",
        "update": r"ON\s+UPDATE",
    }  # fmt: skip
    trigger_matches = {
        trigger: list(
            re.finditer(
                rf"\b{regex}\b", references_part_masked, flags=re.IGNORECASE
            )
        )
        for trigger, regex in trigger_regexes.items()
    }
    has = {
        trigger: bool(matches) for trigger, matches in trigger_matches.items()
    }

    # ensure each trigger clause occurs at most once
    for trigger, matches in trigger_matches.items():
        if len(matches) > 1:
            msg = (
                "Foreign key declaration cannot contain "
                f"multiple ON {trigger.upper()} clauses"
            )
            raise DBSpecParseError(msg)
    trigger_matches = {
        trigger: matches[0]
        for trigger, matches in trigger_matches.items()
        if matches
    }

    # sort trigger matches by position in declaration
    ordered_matches = sorted(
        trigger_matches.items(), key=lambda item: item[1].start()
    )

    # extract and validate <schema>.<table_name>(<column_list>) portion
    reference_target = (
        references_part[: ordered_matches[0][1].start()].strip()
        if ordered_matches
        else references_part
    )
    (ref_schema, ref_table_name, ref_column_list) = _extract_fullmatch_groups(
        rf"{VALID_SCHEMA_TABLE}(\s+.*|\s*\(.*|)",
        reference_target,
        f"Invalid REFERENCES target: {reference_target!r}",
        flags=re.IGNORECASE,
    )
    ref_table = TableName(schema=ref_schema, name=ref_table_name)
    ref_columns = _parse_csv_identifier_list(
        ref_column_list.strip(), "REFERENCES <column_list>"
    )

    # extract, validate and normalise <action>
    # associated with each trigger clause
    trigger_expressions = {
        trigger: references_part[
            match.end() : (
                ordered_matches[i + 1][1].start()
                if i + 1 < len(ordered_matches)
                else None
            )
        ].strip()
        for i, (trigger, match) in enumerate(ordered_matches)
    }
    actions = dict.fromkeys(trigger_regexes, "NO ACTION")
    for trigger in actions:
        if not has[trigger]:
            continue
        (action,) = _extract_fullmatch_groups(
            f"({FOREIGN_KEY_ACTION})",
            trigger_expressions[trigger],
            (
                f"Invalid ON {trigger.upper()} action: "
                f"{trigger_expressions[trigger]!r}"
            ),
            flags=re.IGNORECASE,
        )
        actions[trigger] = " ".join(action.upper().split())

    return ForeignKey(
        columns=columns,
        ref_table=ref_table,
        ref_columns=ref_columns,
        on_delete=ReferentialAction(actions["delete"]),
        on_update=ReferentialAction(actions["update"]),
    )


def parse_table_declaration(declaration: str) -> Table:
    """Parse a table declaration into a `Table` object.

    See `docs/tables.md` for the expected syntax.
    """
    schema, name = _extract_fullmatch_groups(
        rf"TABLE\s+{VALID_SCHEMA_TABLE}",
        declaration.strip(),
        f"Invalid table declaration: {declaration!r}",
        flags=re.IGNORECASE,
    )
    identifier = TableName(schema=schema, name=name)
    return Table(identifier=identifier)

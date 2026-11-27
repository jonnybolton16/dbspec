# DBSpec Grammar

A `DBSpec` file contains human-readable schema and definitions which are to be turned into idempotent SQL queries for execution in the database.

A single file can define one of the following:
- [a table](#tables)
- [an RLS predicate](#rls-predicates)
- [a trigger](#triggers)
- [a stored procedure](#stored-procedures)

Blank lines and whole-line comments (where the first non-whitespace characters are `--`) may appear anywhere in a file, and are ignored during parsing.

The first non-blank, non-comment line must start with the recognised keyword representing the particular object defined by the file. This must be followed by whitespace or the end of the line.

## Tables

A `DBSpec` file defining a table has the form:
```sql
<table_declaration>

<column_declaration>
<column_declaration>
...

@@ KEYS
<key_declaration>
<key_declaration>
...

@@ CHECKS
<check_declaration>
<check_declaration>
...

@@ RLS POLICIES
<rls_declaration>
<rls_declaration>
...

@@ TRIGGERS
<trigger_declaration>
<trigger_declaration>
...

@@ INDEXES
<index_declaration>
<index_declaration>
...
```

The first non-blank, non-comment line of the file must be a [table declaration](tables.md). This is conventionally followed by a blank line.

The next section contains the table's [column declarations](columns.md), with one single-line declaration per column. All tables require at least one column.

Following the column declarations, any [keys](keys.md), [checks](checks.md), [RLS policies](rls.md), [triggers](triggers.md) and [indexes](indexes.md) can be declared. The grammar for each type of declaration is described on its respective page. The header `@@ <CATEGORY>` must be included to delimit these declarations from the columns, and from each other. Categories are conventionally separated by blank lines.

> **Note:** DBSpec supports an `@@ COLUMNS` header, but it is not required. This header can be used to place columns after another category, if desired.

> **Note:** Any `@@ <CATEGORY>` header can appear more than once, for switching between categories multiple times, if desired.

## RLS Predicates

A `DBSpec` file defining an RLS predicate has the form:
```
TODO
```

## Triggers

A `DBSpec` file defining a trigger has the form:
```
TODO
```

## Stored Procedures

A `DBSpec` file defining a stored procedure has the form:
```
TODO
```

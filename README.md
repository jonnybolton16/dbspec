# DBSpec

`DBSpec` simplifies `SQL Server` schema maintenance by utilising human-readable schema specifications.

The `.dbspec` file format is a friendly, easy-to-parse format for defining tables, columns and other SQL database objects. These files are automatically converted into idempotent SQL queries, allowing complex database schemas to be maintained via simple, readable specification files.

## Usage

A `DBSpec` file contains definitions of database objects, for example:

```sql
TABLE dbo.users

id INT IDENTITY
name VARCHAR(100) NOT NULL
created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME()
archived_at DATETIME2 NULL
```

The `DBSpec` tooling can parse these definitions into native Python objects, and can then generate and run the corresponding SQL queries required to bring the database into the specified state.

These queries are structured to be idempotent, so a change to the schema can be applied without trying to recreate objects that already exist.

## CLI

The `dbspec` CLI provides three core operations:
* `dbspec check` — parse and validate `DBSpec` files without connecting to a database.
* `dbspec diff` — compare the validated definitions with the current database schema, generating the SQL required to reconcile them.
* `dbspec apply` — apply the required changes to the database.

## Grammar

The `DBSpec` tooling requires the `.dbspec` file format to follow strict grammar rules. See the [DBSpec Grammar](docs/grammar.md) for the syntax and supported database object definitions.

## Status

`DBSpec` is currently under development.

The `check` command is nearing completion; the other commands have not yet been developed. Useage and syntax may change.

## Pull requests

Pull requests must add or modify a file in `tests/` before they can be merged. If tests are not require for the PR's changes, @jonnybolton16 can apply the `tests-not-required` label to waive this check.

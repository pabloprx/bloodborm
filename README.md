<div align="center">

<img src="assets/bloodborm.svg" alt="bloodbORM: change the struct, get the migration" width="760">

**Schema migrations for [Blood](https://blood-lang.org), written in Blood. Even the SQLite engine is Blood.**

[Quick start](#quick-start) · [Use it in your app](#use-it-in-your-app) · [Benchmark](bench/README.md) · [Limits](#limits)

[![test](https://github.com/pabloprx/bloodborm/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/pabloprx/bloodborm/actions/workflows/test.yml)

</div>

> [!WARNING]
> **This is an experiment.** Blood is early pre-alpha, and so is this. It needs Blood 0.0.21 and works with SQLite only: **no Postgres**. Make a [backup](#backups) before you migrate data that you need.

Your tables are structs:

```rust
@derive(sql.Table)
@sql.Table(name: "users")
pub struct User {
    pub id: i64,
    @sql.Table(unique: true) pub email: str,
    pub bio: Option<str>,
    pub age: Option<i64>, // new
}
```

<img src="assets/demo.svg" alt="Terminal: generate add_age writes ALTER TABLE users ADD COLUMN age INTEGER, and migrate applies it. After a rename of bio, plan stops and says that the column is in the database but not in the struct." width="760">

- **It never writes `DROP` or `RENAME`.** A change that can lose data stops the plan and tells you what to do.
- **The database engine reads both sides.** Your structs become a scratch database. bloodbORM compares what the engine reports for each one.
- **One program.** No Node, no config file, no snapshot files. Your structs are compiled into it.
- **Tested against real SQLite.** [`fuzz/fuzz.py`](fuzz/fuzz.py) makes random schema changes and compares each result with `sqlite3`. CI runs 3,000 on Linux and macOS for each push. Run it yourself: `python3 fuzz/fuzz.py 10000`.

The name says ORM, but today it does the migrations. Blood's `sql` package runs the queries.

## Really fast

<img src="assets/check.svg" alt="Time to check 100 tables, median: bloodbORM 21 ms, sqldef 34 ms, Atlas 89 ms, Alembic 517 ms, Prisma 7 718 ms, Drizzle Kit 736 ms" width="760">

To check a schema of 100 tables, it is **1.7x faster than sqldef**, which is written in Go, and **36x faster than Drizzle Kit** (`push` with no changes). A large part of the gap to the Node and Python tools is their start time.

It does not win everything: to apply 100 tables, sqldef is 3.3x faster and Atlas is 1.5x faster. [All the numbers, the raw data and how to run it](bench/README.md).

## Quick start

[Install Blood](https://github.com/anomalyco/blood#get-started), then try the example app (`demo.blood`: a `users` table and a `posts` table):

```sh
git clone https://github.com/pabloprx/bloodborm && cd bloodborm
blood pkg fetch
blood build bloodborm.demo.main -o ./demo
./demo plan                 # show the SQL
./demo generate first       # write migrations/0001_first.sql
./demo migrate              # apply it to app.db
./demo check                # exit 0: the database matches
```

The benchmark uses `--release`. That build is faster to run and slower to make.

Blood changes fast. If a newer version refuses this project, put `BLOOD_TOOLCHAIN=0.0.21` before the `blood` commands.

Now add a field to `User` in `demo.blood`, for example `pub age: Option<i64>,`. Build again, then run `generate add_age` and `migrate`. Your rows stay.

## Use it in your app

bloodbORM is not in a package registry. Clone it next to your app in a workspace. In `bloodborm/package.blood`, remove the `toolchain` line and the `grants` block: they go in `workspace.blood`.

`workspace.blood`:

```blood
Workspace {
    toolchain: "0.0.21"
    members: ["app", "bloodborm"]
    grants: [
        Grant { via: ["sql.sqlite", "bsqlite"], caps: [.Clock, .Fs, .Stdio] }
    ]
}
```

`app/package.blood`:

```blood
Package {
    name: "app"
    entry: "app.main"
    deps: [
        Dep { name: "bloodborm", caps: [.Clock, .Fs, .Stdio] }
        Dep { name: "sql", source: .Blood, caps: [.Clock] }
        Dep { name: "sql.sqlite", source: .Blood, caps: [.Clock, .Fs, .Stdio] }
    ]
}
```

`app/main.blood`:

```blood
namespace app

@derive(sql.Table)
@sql.Table(name: "users")
pub struct User {
    pub id: i64,
    @sql.Table(unique: true) pub email: str,
    pub bio: Option<str>,
    @sql.Table(default_expr: "0") pub score: i64,
}

pub fn main() -> u8 needs { std.sys.Host } {
    bloodborm.run([bloodborm.table<User>()], std.os.args())
}
```

Then, in the workspace folder:

```sh
blood pkg lock
blood build app.main -o ./app-db
./app-db plan
```

### If your app already has a `main`

Blood 0.0.20 refuses to build a second `main` that uses `sql.sqlite` in the same package (`unsupported generics`). Put the command line in its own package. In `app/main.blood`, keep your `main` and add a public list of the tables:

```blood
pub fn tables() -> Vec<bloodborm.TableSpec> { [bloodborm.table<User>()] }
```

Add `"dbtool"` to `members` in `workspace.blood`. Make `dbtool/package.blood`:

```blood
Package {
    name: "dbtool"
    entry: "dbtool.main"
    deps: [
        Dep { name: "app", caps: [.Clock, .Fs, .Stdio] }
        Dep { name: "bloodborm", caps: [.Clock, .Fs, .Stdio] }
        Dep { name: "sql", source: .Blood, caps: [.Clock] }
        Dep { name: "sql.sqlite", source: .Blood, caps: [.Clock, .Fs, .Stdio] }
    ]
}
```

And `dbtool/main.blood`:

```blood
namespace dbtool

pub fn main() -> u8 needs { std.sys.Host } {
    bloodborm.run(app.tables(), std.os.args())
}
```

Run `blood pkg lock`, then `blood build dbtool.main -o ./app-db`.

### In code

`bloodborm.plan(specs)` returns the same plan for the open `sql.Db`: `statements`, `problems` and `notes`.

## Commands

| Command | What it does | Exit status |
|---|---|---|
| `plan` | Shows the SQL and the problems | 1 if there are problems |
| `generate NAME` | Writes the next `NNNN_NAME.sql`. `NAME` can have a-z, 0-9 and `_`. It never overwrites a file | 1 if there are files to apply, problems, or no changes |
| `migrate` | Applies new files in order, each one in a transaction | 1 if a file fails. The files before it stay applied |
| `check` | Compares only | 1 if the database is different, or a migration is waiting |

`--db FILE` sets the database (default `app.db`). `--dir FOLDER` sets the migrations folder (default `migrations`). A wrong command line or a bad `NAME` exits with 2. All other errors exit with 1.

In CI there is no database yet. Run `migrate` on a new file first, then `check`:

```sh
./app-db --db ci.db migrate && ./app-db --db ci.db check
```

## What it changes, and what it does not

It writes only these steps:

- `CREATE TABLE` for a new table.
- `ADD COLUMN` for a new column that is an `Option` or has a constant default.
- `ADD COLUMN` and `CREATE UNIQUE INDEX` for a new `unique` column that is an `Option` with no default.

All other changes are problems: a removed or renamed column, or a different type, NULL rule, default, primary key or UNIQUE rule. One problem blocks the full migration. It never writes `DROP` or `RENAME`.

To make such a change, write the SQL yourself in the next file, for example `migrations/0002_rename.sql`, and run `migrate`. Then `check` tells you if the result matches the structs.

`migrate` runs with foreign keys off. So you can copy a table, drop the old one and rename the copy, and `ON DELETE CASCADE` does not delete the rows of other tables. This also means that a `DELETE` in a migration does not cascade. After each file, `migrate` stops with an error if a table has more rows than before that point to a row that does not exist. That file is already applied, and the next `migrate` does not show the error again: correct the rows in a new migration.

When you drop a table, SQLite also drops its indexes and triggers. Make the indexes again in the same file. A migration file cannot have `CREATE TRIGGER`, so make triggers again with the `sqlite3` tool.

If the database has a trigger, also on another table, `bsqlite` refuses `RENAME TO`, `RENAME COLUMN` and `DROP COLUMN` with `Error.Usage`. Put a `DROP TRIGGER` for each trigger at the start of the file. After `migrate`, make the triggers again with the `sqlite3` tool.

Do not rename the old table first. SQLite then changes the foreign keys of other tables to the old name, and they break when you drop it.

If a `STRICT` table has a comment with `)` after its options, `plan` does not see that it is `STRICT`. A column type that `STRICT` refuses then fails in `migrate`, and that file is rolled back.

## Backups

`migrate` moves all changes into the database file before it exits. If another program uses the database, some changes can stay in `app.db-wal`. The safe way to make a backup is `sqlite3 app.db ".backup backup.db"`. If you copy files, stop the other programs and copy `app.db` and `app.db-wal` together.

## Limits

- SQLite only. No relations, foreign keys or CHECK rules.
- A `sql_type` or `default_expr` with `COLLATE`, `REFERENCES` or `CHECK` is a problem, because bloodbORM cannot compare it. If you need one of these, write it in a migration by hand. bloodbORM does not report these rules when only the database has them.
- It ignores tables with no struct, normal indexes, and unique indexes that are partial or have more than one column. It also does not report triggers, views, `AUTOINCREMENT`, `WITHOUT ROWID` or `STRICT`.
- The engine is `bsqlite`, which is written in Blood. It does not accept all SQLite SQL. For example, version 0.0.21 refuses to write to a database that has an index on an expression.
- `bsqlite` 0.0.21 cannot write to a database after `ANALYZE` or `PRAGMA optimize`, or with `auto_vacuum`. To correct this, use the `sqlite3` tool: `DROP TABLE sqlite_stat1;`, or `PRAGMA auto_vacuum=0; VACUUM;`.
- `bsqlite` 0.0.20 can fail with `Error.Internal` when one migration file changes about 1 GB or more. The file is rolled back. For a large table, put the copy in one file, and the `DROP TABLE` and `RENAME` in the next file.
- The database cannot be a symlink, a read-only file or a UTF-16 database.
- All commands open an existing database for writing and set it to WAL mode, also `plan` and `check`.
- Do not run two `migrate` or two `generate` commands at the same time. Two `generate` commands can write files with the same number, and then `migrate` refuses them.
- Do not edit a migration after you apply it. `migrate` stops if a file changed.

## License

[MIT](LICENSE). Built with [Claude Code](https://claude.com/claude-code). This is a community project. It is not part of Blood and its authors did not review it. The look is a tribute to [blood-lang.org](https://blood-lang.org).

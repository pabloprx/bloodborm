# BloodbORM

BloodbORM compares your Blood structs with a SQLite database and writes the migration between them.
It is a small library and command line, like Drizzle Kit, for the [Blood](https://blood-lang.org) language.

> **Pre-alpha.** Blood is pre-alpha, and so is this. It needs Blood 0.0.19. Make a backup before you migrate data that you need.

## Quick start

Try the example app from this folder (`demo.blood`: a `users` table and a `posts` table):

```sh
blood build bloodborm.demo.main -o ./demo
./demo plan                 # show the SQL
./demo generate first       # write migrations/0001_first.sql
./demo migrate              # apply it to app.db
./demo check                # exit 0: the database matches
```

Now add a field to `User` in `demo.blood`, for example `pub age: Option<i64>,`. Build again, then run `generate add_age` and `migrate`. Your rows stay.

## Use it in your app

BloodbORM is not published. Put its folder next to your app in a workspace. In `bloodborm/package.blood`, remove the `toolchain` line and the `grants` block: they go in `workspace.blood`.

`workspace.blood`:

```blood
Workspace {
    toolchain: "0.0.19"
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

In code, `bloodborm.plan(specs)` returns the same plan for the open `sql.Db`: `statements`, `problems` and `notes`.

## Commands

| Command | What it does | Exit status |
|---|---|---|
| `plan` | Shows the SQL and the problems | 1 if there are problems |
| `generate NAME` | Writes the next `NNNN_NAME.sql`. It never overwrites a file | 1 if there are files to apply, problems, or no changes |
| `migrate` | Applies new files in order, each one in a transaction | 1 if a file fails |
| `check` | Compares only. Use it in CI | 1 if the database is different |

`--db FILE` sets the database (default `app.db`). `--dir FOLDER` sets the migrations folder (default `migrations`). A wrong command line exits with 2.

## What it changes, and what it does not

It writes only these steps:

- `CREATE TABLE` for a new table.
- `ADD COLUMN` for a new column that is an `Option` or has a constant default.
- `ADD COLUMN` and `CREATE UNIQUE INDEX` for a new `unique` column that is an `Option` with no default.

All other changes are problems: a removed or renamed column, or a different type, NULL rule, default, primary key or UNIQUE rule. One problem blocks the full migration. It never writes `DROP` or `RENAME`.

To make such a change, write the SQL yourself in the next file, for example `migrations/0002_rename.sql`, and run `migrate`. Then `check` tells you if the result matches the structs.

## Limits

- SQLite only. No relations, foreign keys or CHECK rules.
- It ignores tables with no struct, normal indexes, and unique indexes that are partial or have more than one column.
- The engine is `bsqlite`, which is written in Blood. It does not accept all SQLite SQL. For example, version 0.0.19 refuses `DEFAULT (1+1)`.
- All commands open an existing database for writing and set it to WAL mode, also `plan` and `check`.
- Do not run two `migrate` commands at the same time.
- Do not edit a migration after you apply it. `migrate` stops if a file changed.

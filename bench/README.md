# Benchmark

Each tool gets the same schema: 10 or 100 tables with 8 columns, no rows. The commands run as a person runs them, so the start of the program counts. For Node and Python tools, the start is a large part of the time.

- **check**: compare a SQLite database that is up to date with the schema in code. The answer must be "no changes".
- **migrate**: apply one file with all the `CREATE TABLE` statements to a new database. sqldef and `sqlite3` keep no migration history, so they do less work here.

Median time in ms, 40 runs each, 2026-12-23, with Blood 0.0.19:

| check | 10 tables | 100 tables |
|---|--:|--:|
| **bloodbORM** | **4.9** | **20.5** |
| sqldef 3.11.32 | 5.8 | 34.4 |
| Atlas community 1.3.1 | 22.6 | 89.1 |
| Alembic 1.20.1 | 353.1 | 517.3 |
| Prisma 7.10.1 | 678.6 | 718.1 |
| Drizzle Kit 0.31.11 | 612.8 | 735.6 |

| migrate | 10 tables | 100 tables |
|---|--:|--:|
| sqldef 3.11.32 | 7.5 | 28.7 |
| Atlas community 1.3.1 | 24.7 | 63.7 |
| **bloodbORM** | **8.9** | **94.2** |
| `sqlite3` 3.45.1, one transaction per table | 13.1 | 271.3 |
| Django 6.1.4 | 248.3 | 465.7 |
| Drizzle Kit 0.31.11 | 509.1 | 582.5 |
| Alembic 1.20.1 | 357.9 | 808.0 |
| Prisma 7.10.1 | 729.9 | 927.0 |

Every time that we measured is in [`results/`](results/). The exact commands are at the top of [`run.sh`](run.sh).

## Read this before you quote a number

- The machine was a shared cloud VM: 4 vCPU AMD EPYC, 8 GB RAM, Ubuntu 24.04. It has noise. With 10 tables, bloodbORM and sqldef are too close to call.
- bloodbORM reads its schema from structs that are compiled into the program. The others read a file each time. The release build of the 100-table program took about 3 minutes on this machine, with another build at the same time.
- bloodbORM compares less than some of the others: it does not look at normal indexes, foreign keys or CHECK rules. This schema has none of them.
- Drizzle Kit has no command that only compares, so its check is `drizzle-kit push` on a database with no changes.
- Each tool uses its own SQLite settings. bloodbORM uses WAL mode with `synchronous = NORMAL`, which helps it in `migrate`.
- This measures migration tools, not queries. bloodbORM does not run your queries: Blood's `sql` package does.
- Django has no command that compares a live database with the models, so it is not in the first table.
- Prisma 8 has different commands. It was not measured.

## Where the time goes

Profile of `migrate` with 100 tables (`blood build --release --symbols`, then `perf record -g`): about 90% is in `run_schema_edit` of `bsqlite`, Blood's SQLite engine. It reads the full schema again after each `CREATE TABLE`, so the time for each table grows with the number of tables.

## Run it

Linux x86-64 with Blood 0.0.20, Node, Python and `sqlite3`:

```sh
bench/install.sh /tmp/bench/s100 100   # installs the tools in /tmp/bench/tools
PATH=/tmp/bench/tools/bin:/tmp/bench/tools/py/bin:$PATH bench/run.sh /tmp/bench/s100
```

`run.sh` first shows that each command does its job. Then it measures. With `verify` as the second argument, it does not measure. The versions are pinned, but not for Atlas: its download is always the latest community build.

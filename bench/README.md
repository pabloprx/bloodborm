# Benchmark

Each tool gets the same schema: 10 or 100 tables with 8 columns, no rows. The commands run as a person runs them, so the start of the program counts. For Node and Python tools, the start is a large part of the time.

- **check**: compare a SQLite database that is up to date with the schema in code. The answer must be "no changes".
- **migrate**: apply one file with all the `CREATE TABLE` statements to a new database. sqldef and `sqlite3` keep no migration history, so they do less work here.

Median time in ms, 40 runs each, 2026-12-23:

| check | 10 tables | 100 tables |
|---|--:|--:|
| **BloodbORM** | **4.8** | **16.3** |
| sqldef 3.11.32 | 5.5 | 28.5 |
| Atlas community 1.3.1 | 21.2 | 80.5 |
| Alembic 1.20.1 | 377.2 | 519.4 |
| Prisma 7.10.1 | 672.5 | 727.4 |
| Drizzle Kit 0.31.11 | 556.7 | 744.6 |

| migrate | 10 tables | 100 tables |
|---|--:|--:|
| sqldef 3.11.32 | 9.0 | 29.2 |
| Atlas community 1.3.1 | 26.4 | 59.1 |
| **BloodbORM** | **12.0** | **87.0** |
| `sqlite3` 3.45.1, one transaction per table | 23.9 | 291.6 |
| Django 6.1.4 | 295.4 | 497.4 |
| Drizzle Kit 0.31.11 | 529.8 | 578.0 |
| Alembic 1.20.1 | 399.4 | 975.1 |
| Prisma 7.10.1 | 783.4 | 1149.3 |

## Read this before you quote a number

- The machine was a shared cloud VM: 4 vCPU AMD EPYC, 8 GB RAM, Ubuntu 24.04. It has noise. With 10 tables, BloodbORM and sqldef are too close to call.
- BloodbORM reads its schema from structs that are compiled into the program. The others read a file each time. The release build of the 100-table program took about 3 minutes on this machine, with another build at the same time.
- This measures migration tools, not queries. BloodbORM does not run your queries: Blood's `sql` package does.
- Django has no command that compares a live database with the models, so it is not in the first table.
- Prisma 8 has different commands. It was not measured.

## Where the time goes

Profile of `migrate` with 100 tables: about 90% is in `run_schema_edit` of `bsqlite`, Blood's SQLite engine. It reads the full schema again after each `CREATE TABLE`, so the time for each table grows with the number of tables.

## Run it

You need Blood 0.0.19, Node, Python, `atlas`, `sqlite3def`, `sqlite3` and [`hyperfine`](https://github.com/sharkdp/hyperfine).

1. `python3 bench/setup.py /tmp/s100 100` writes the schema for each tool.
2. BloodbORM: copy this repository, replace `demo.blood` with `/tmp/s100/blood/demo.blood`, run `blood pkg fetch`, then `blood build bloodborm.demo.main --release -o /tmp/s100/blood/app`.
3. Install `drizzle-kit`, `drizzle-orm` and `better-sqlite3` in `drizzle/`, and `@prisma/prisma7` and `prisma@7` in `prisma/`. Put `alembic` and `django` in the active Python environment.
4. Make the first migration with each tool, in its folder:
   - `blood`: `./app generate init`
   - `drizzle`: `drizzle-kit generate`
   - `prisma`: `prisma7 migrate diff --from-empty --to-schema schema.prisma --script > migrations/0001_init/migration.sql`, and `migrations/migration_lock.toml` with `provider = "sqlite"`
   - `alembic`: `alembic revision --autogenerate -m init`
   - `django`: `python manage.py makemigrations app`
   - `atlas`: `atlas migrate diff init --dir file://migrations --to file://../schema.sql --dev-url "sqlite://dev?mode=memory"`
5. `bench/run.sh /tmp/s100 verify` shows that each command does its job. Without `verify`, it also measures.

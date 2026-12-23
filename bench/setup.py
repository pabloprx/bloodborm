"""Makes the same schema for each migration tool: python3 setup.py OUT_DIR TABLES"""
import pathlib
import sys

out, n = pathlib.Path(sys.argv[1]), int(sys.argv[2])
# name, SQL type, nullable, default
COLS = [("email", "TEXT", 0, None), ("name", "TEXT", 0, None), ("bio", "TEXT", 1, None), ("score", "INTEGER", 0, 0),
        ("active", "INTEGER", 0, 1), ("created_at", "TEXT", 0, None), ("note", "TEXT", 1, None)]
T = [f"t{i:03}" for i in range(n)]


def w(path, text):
    p = out / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


# One SQL file, for sqlite3, Atlas and sqldef
w("schema.sql", "".join(
    f'CREATE TABLE "{t}" (\n  "id" INTEGER NOT NULL PRIMARY KEY' + "".join(
        f',\n  "{c}" {ty}{"" if null else " NOT NULL"}{"" if d is None else f" DEFAULT {d}"}' for c, ty, null, d in COLS)
    + "\n);\n" for t in T))

# BloodbORM
ty = {"TEXT": "str", "INTEGER": "i64"}
w("blood/demo.blood", "namespace bloodborm.demo\n\n" + "".join(
    f'@derive(sql.Table)\n@sql.Table(name: "{t}")\npub struct {t.upper()} {{\n    pub id: i64,\n' + "".join(
        ("" if d is None else f'    @sql.Table(default_expr: "{d}")\n') +
        f'    pub {c}: {f"Option<{ty[s]}>" if null else ty[s]},\n' for c, s, null, d in COLS) + "}\n\n" for t in T)
  + "pub fn main() -> u8 needs { std.sys.Host } {\n    let t: Vec<bloodborm.TableSpec> = []\n"
  + "".join(f"    t.push(bloodborm.table<{t.upper()}>())\n" for t in T) + "    bloodborm.run(t, std.os.args())\n}\n")

# Drizzle Kit
w("drizzle/schema.ts", 'import { integer, sqliteTable, text } from "drizzle-orm/sqlite-core";\n' + "".join(
    f'export const {t} = sqliteTable("{t}", {{ id: integer().primaryKey().notNull()' + "".join(
        f', {c}: {s.lower()}()' + ("" if null else ".notNull()") + ("" if d is None else f".default({d})")
        for c, s, null, d in COLS) + " });\n" for t in T))
w("drizzle/drizzle.config.ts", 'export default { dialect: "sqlite", schema: "./schema.ts", out: "./migrations", dbCredentials: { url: "app.db" } };\n')

# Prisma Migrate
w("prisma/schema.prisma", 'datasource db {\n  provider = "sqlite"\n}\n' + "".join(
    f"model {t} {{\n  id Int @id\n" + "".join(
        f'  {c} {"String" if s == "TEXT" else "Int"}{"?" if null else ""}{"" if d is None else f" @default({d})"}\n'
        for c, s, null, d in COLS) + "}\n" for t in T))
w("prisma/prisma.config.ts", 'import { defineConfig } from "prisma/config";\nexport default defineConfig({ schema: "schema.prisma", migrations: { path: "migrations" }, datasource: { url: "file:./app.db" } });\n')

# Alembic
w("alembic/models.py", "from sqlalchemy import Column, Integer, MetaData, Table, Text\n\nmeta = MetaData()\n" + "".join(
    f'Table("{t}", meta, Column("id", Integer, primary_key=True)' + "".join(
        f', Column("{c}", {"Text" if s == "TEXT" else "Integer"}, nullable={bool(null)}'
        + ("" if d is None else f', server_default="{d}"') + ")" for c, s, null, d in COLS) + ")\n" for t in T))
w("alembic/alembic.ini", "[alembic]\nscript_location = migrations\nprepend_sys_path = .\n")
w("alembic/migrations/env.py", """from alembic import context
from sqlalchemy import create_engine
from models import meta

with create_engine("sqlite:///app.db").connect() as c:
    context.configure(connection=c, target_metadata=meta, compare_server_default=True)
    with context.begin_transaction():
        context.run_migrations()
""")
w("alembic/migrations/script.py.mako", '''revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}
from alembic import op
import sqlalchemy as sa


def upgrade():
    ${upgrades}
''')
(out / "alembic/migrations/versions").mkdir(exist_ok=True)

# Django
w("django/app/__init__.py", "")
w("django/app/models.py", "from django.db import models\n\n" + "".join(
    f"class {t.upper()}(models.Model):\n    id = models.IntegerField(primary_key=True)\n" + "".join(
        f'    {c} = models.{"TextField" if s == "TEXT" else "IntegerField"}(null={bool(null)}'
        + ("" if d is None else f", db_default={d}") + ")\n" for c, s, null, d in COLS)
    + f'\n    class Meta:\n        db_table = "{t}"\n\n' for t in T))
w("django/manage.py", '''import sys
from django.conf import settings
from django.core.management import execute_from_command_line

settings.configure(INSTALLED_APPS=["app"], DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": "app.db"}})
execute_from_command_line(sys.argv)
''')

for d in ("atlas", "sqldef", "sqlite3"):
    (out / d).mkdir(exist_ok=True)

#!/bin/bash
# Linux x86-64. usage: bench/install.sh DIR TABLES   Makes DIR ready for run.sh. Needs blood, node, python3 and sqlite3.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd); mkdir -p "$1"; dir=$(cd "$1" && pwd); tools=$(dirname "$dir")/tools
mkdir -p "$tools/bin"; export PATH="$tools/bin:$tools/py/bin:$PATH" NO_COLOR=1 CI=1
python3 "$repo/bench/setup.py" "$dir" "$2"

if [ ! -d "$tools/py" ]; then
  python3 -m venv "$tools/py"
  "$tools/py/bin/pip" install -q alembic==1.20.1 django==6.1.4
  curl -fsSL https://release.ariga.io/atlas/atlas-community-linux-amd64-latest -o "$tools/bin/atlas"
  chmod +x "$tools/bin/atlas"
  curl -fsSL https://github.com/sqldef/sqldef/releases/download/v3.11.32/sqlite3def_linux_amd64.tar.gz | tar xz -C "$tools/bin"
  curl -fsSL https://github.com/sharkdp/hyperfine/releases/download/v1.19.0/hyperfine-v1.19.0-x86_64-unknown-linux-gnu.tar.gz | tar xz -C "$tools" --strip-components 1
  mv "$tools/hyperfine" "$tools/bin/"
  mkdir -p "$tools/drizzle" "$tools/prisma"
  (cd "$tools/drizzle" && npm init -y >/dev/null && npm i --silent drizzle-kit@0.31.11 drizzle-orm@0.45.4 better-sqlite3@13.2.0)
  (cd "$tools/prisma" && npm init -y >/dev/null && npm i --silent @prisma/prisma7@7.10.1 prisma@7.10.1)
fi
ln -sfn "$tools/drizzle/node_modules" "$dir/drizzle/node_modules"
ln -sfn "$tools/prisma/node_modules" "$dir/prisma/node_modules"

mkdir -p "$dir/build"
cp "$repo"/{package.blood,package.lock,plan.blood,cli.blood} "$dir/blood/demo.blood" "$dir/build/"
(cd "$dir/build" && blood pkg fetch && blood build bloodborm.demo.main --release -o "$dir/blood/app")

# Each tool makes its own first migration.
(cd "$dir/blood" && ./app generate init)
(cd "$dir/drizzle" && node_modules/.bin/drizzle-kit generate | tail -1)
(cd "$dir/prisma" && mkdir -p migrations/0001_init && echo 'provider = "sqlite"' > migrations/migration_lock.toml &&
  node_modules/.bin/prisma7 migrate diff --from-empty --to-schema schema.prisma --script > migrations/0001_init/migration.sql)
(cd "$dir/alembic" && alembic revision --autogenerate -m init | tail -1)
(cd "$dir/django" && python manage.py makemigrations app | tail -1)
(cd "$dir/atlas" && atlas migrate diff init --dir file://migrations --to file://../schema.sql --dev-url "sqlite://dev?mode=memory")
echo "Ready. Next: PATH=$tools/bin:$tools/py/bin:\$PATH $repo/bench/run.sh $dir"

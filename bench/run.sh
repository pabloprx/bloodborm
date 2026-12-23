#!/bin/bash
# Linux, bash 4 or newer. usage: bench/run.sh DIR   DIR comes from setup.py, and each tool has made its migration in it.
# First shows that every command does its job. Then measures them one at a time.
set -euo pipefail
cd "$1"; here=$PWD; export NO_COLOR=1 CI=1
declare -A migrate check
migrate[blood]="./app migrate"
check[blood]="./app check"
migrate[drizzle]="node_modules/.bin/drizzle-kit migrate"
check[drizzle]="node_modules/.bin/drizzle-kit push"
migrate[prisma]="node_modules/.bin/prisma7 migrate deploy"
check[prisma]="node_modules/.bin/prisma7 migrate diff --from-config-datasource --to-schema schema.prisma --exit-code"
migrate[alembic]="alembic upgrade head"
check[alembic]="alembic check"
migrate[atlas]="atlas migrate apply --url sqlite://app.db --dir file://migrations"
check[atlas]="atlas schema diff --from sqlite://app.db --to file://../schema.sql --dev-url sqlite://dev?mode=memory --exclude atlas_schema_revisions"
migrate[sqldef]="sqlite3def app.db --file ../schema.sql"
check[sqldef]="sqlite3def app.db --dry-run --file ../schema.sql"
migrate[django]="python manage.py migrate app"
migrate[sqlite3]="sqlite3 app.db '.read ../schema.sql'"
tools="blood atlas sqldef drizzle prisma alembic django sqlite3"

for t in $tools; do
  cd "$here/$t"; rm -f app.db app.db-*
  echo "== $t"
  sh -c "${migrate[$t]}" 2>&1 | tail -2
  echo "tables: $(sqlite3 app.db "SELECT count(*) FROM sqlite_master WHERE type='table' AND name GLOB 't[0-9]*'") $(sqlite3 app.db 'PRAGMA integrity_check')"
  if [ -n "${check[$t]:-}" ]; then sh -c "${check[$t]}" 2>&1 | tail -2; fi
done
[ "${2:-}" = verify ] && exit

# The tools take turns, so noise on the machine reaches all of them.
rm -rf "$here/times"; mkdir "$here/times"
for round in 1 2 3 4 5; do
  for t in $tools; do
    cd "$here/$t"
    if [ -n "${check[$t]:-}" ]; then
      hyperfine -N -w 1 -r 8 --style none --export-json "$here/times/check-$t-$round.json" "${check[$t]}" >/dev/null
    fi
    hyperfine -N -w 1 -r 8 --style none -p 'rm -f app.db app.db-wal app.db-shm app.db-journal' --export-json "$here/times/migrate-$t-$round.json" "${migrate[$t]}" >/dev/null
  done
done
cd "$here/times"
python3 - <<'PY'
import collections, glob, json, statistics as st
times = collections.defaultdict(list)
for f in sorted(glob.glob("*.json")):
    times[f.rsplit("-", 1)[0]] += [t * 1000 for t in json.load(open(f))["results"][0]["times"]]
print("job\tmedian ms\tp25\tp75\tmin\truns")
for job, t in sorted(times.items(), key=lambda x: (x[0].split("-")[0], st.median(x[1]))):
    q = st.quantiles(t, n=4)
    print(f"{job}\t{st.median(t):.1f}\t{q[0]:.1f}\t{q[2]:.1f}\t{min(t):.1f}\t{len(t)}")
PY

"""Compares bloodbORM with the real SQLite on random schemas: python3 fuzz/fuzz.py [CASES] [SEED]

Each case makes a database with sqlite3, asks bloodbORM for a plan to a random wanted table, and checks it:
- "No changes" only if SQLite reports the same columns for both tables.
- The SQL works in SQLite, keeps every row, and gives the wanted columns. Then `check` is clean.
- A problem only if the change is not one that bloodbORM promises to do.
"""
import pathlib
import random
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

CASES = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else random.randrange(10**6)
REPO = pathlib.Path(__file__).resolve().parent.parent
# The wanted table comes from a file, so one build does all the cases.
DRIVER = """namespace bloodborm.demo

pub fn tables() -> Vec<bloodborm.TableSpec> { [] }

pub fn main() -> u8 needs { std.sys.Host } {
    let create_sql = try { std.sys.Fs.read_text("want.sql")? } catch { _ => { return 9 }, }
    bloodborm.run([bloodborm.TableSpec { name: "t", create_sql }], std.os.args())
}
"""
TYPES = ["TEXT", "INTEGER", "REAL", "BLOB", "VARCHAR(20)", "DECIMAL(10, 2)"]
DEFAULTS = [None, None, None, "0", "-1.5", "'x'", "'it''s, (ok)'", "''", "NULL", "(7)", "CURRENT_TIMESTAMP"]
NAMES = ["a", "b", "c d", "order", "E", 'q"q', "é"]


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def random_column(rng, name):
    return (name, rng.choice(TYPES), rng.random() < .5, rng.random() < .2, rng.choice(DEFAULTS))


def change_one(rng, col):
    """Changes only one property, so a bug in one rule cannot hide behind another difference."""
    i = rng.randint(1, 4)
    return col[:i] + (random_column(rng, col[0])[i],) + col[i + 1:]


def create(cols):
    """The same format as @derive(sql.Table)."""
    out = ['"id" INTEGER PRIMARY KEY NOT NULL']
    for name, ty, notnull, unique, default in cols:
        out.append(quote(name) + " " + ty + " NOT NULL" * notnull + " UNIQUE" * unique
                   + (f" DEFAULT {default}" if default else ""))
    return 'CREATE TABLE IF NOT EXISTS "t" (' + ", ".join(out) + ")"


def describe(db):
    """What SQLite says about t, without the order of the columns."""
    unique = set()
    for _, index, is_unique, origin, partial in db.execute('PRAGMA index_list("t")'):
        cols = [r[2] for r in db.execute(f"PRAGMA index_info({quote(index)})")]
        if is_unique and origin != "pk" and not partial and len(cols) == 1:
            unique.add(cols[0])
    return {name: (ty, notnull, None if default == "NULL" else default, pk, name in unique)
            for _, name, ty, notnull, default, pk, _ in db.execute('PRAGMA table_xinfo("t")')}


def is_promised(old, want):
    """True if the README says that bloodbORM does this change."""
    if any(want.get(name) != col for name, col in old.items()):
        return False
    for name in want.keys() - old.keys():
        _, notnull, default, _, unique = want[name]
        if default == "CURRENT_TIMESTAMP" or (notnull and default is None) or (unique and (notnull or default)):
            return False
    return True


def run_case(rng, app, folder):
    path = folder / "app.db"
    old = [random_column(rng, n) for n in rng.sample(NAMES, rng.randint(0, 4))]
    want = [c if rng.random() < .8 else change_one(rng, c) for c in old if rng.random() < .95]
    used = {c[0] for c in old}
    want += [random_column(rng, n) for n in NAMES if n not in used and rng.random() < .25]
    rng.shuffle(want)

    db = sqlite3.connect(path, isolation_level=None)
    db.execute(create(old))
    for i in range(3):
        values = [i + 1] + [f"v{i}" for _ in old]
        db.execute(f"INSERT INTO t VALUES ({','.join('?' * len(values))})", values)
    before, rows = describe(db), db.execute("SELECT * FROM t ORDER BY id").fetchall()
    db.close()
    scratch = sqlite3.connect(":memory:")
    scratch.execute(create(want))
    target = describe(scratch)
    (folder / "want.sql").write_text(create(want))

    def tool(command):
        r = subprocess.run([app, command], cwd=folder, capture_output=True, text=True, timeout=30)
        return r.returncode, r.stdout + r.stderr

    code, said = tool("plan")
    if said.startswith("No changes."):
        assert code == 0 and before == target, "says clean, but SQLite sees a difference"
        return "clean"
    if code != 0:
        assert "problem: " in said, "fails without a problem"
        assert not is_promised(before, target), "refuses a change that it promises"
        return "blocked"
    assert is_promised(before, target), "accepts a change that it must refuse"
    db = sqlite3.connect(path, isolation_level=None)
    db.executescript(said)
    assert describe(db) == target, "the SQL does not give the wanted columns"
    names = ", ".join(quote(n) for n in ["id"] + [c[0] for c in old])
    assert db.execute(f"SELECT {names} FROM t ORDER BY id").fetchall() == rows, "rows changed"
    # SQLite 3.45 reports "NULL value" after ADD COLUMN x NOT NULL DEFAULT -1.5, but it reads -1.5. UPDATE writes the value.
    db.execute("UPDATE t SET id = id")
    assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "the database is damaged"
    db.close()
    assert tool("check")[0] == 0, "check is not clean after the migration"
    return "migrated"


def try_case(i, app, folder):
    folder.mkdir()
    try:
        result = run_case(random.Random(f"{SEED}-{i}"), app, folder)
    except Exception as e:
        db = sqlite3.connect(folder / "app.db").execute("SELECT sql FROM sqlite_master WHERE name = 't'").fetchone()
        said = subprocess.run([app, "plan"], cwd=folder, capture_output=True, text=True)
        return f"case {i}, seed {SEED}: {e!r}\ndatabase: {db}\nwant: {(folder / 'want.sql').read_text()}\n{said.stdout}{said.stderr}"
    shutil.rmtree(folder)
    return result


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        build, app = tmp / "build", str(tmp / "app")
        build.mkdir()
        for name in ("package.blood", "package.lock", "plan.blood", "cli.blood"):
            shutil.copy(REPO / name, build)
        (build / "demo.blood").write_text(DRIVER)
        subprocess.run(["blood", "pkg", "fetch"], cwd=build, check=True)
        subprocess.run(["blood", "build", "bloodborm.demo.main", "-o", app], cwd=build, check=True)
        print(f"{CASES} cases, seed {SEED}, SQLite {sqlite3.sqlite_version}", flush=True)
        with ThreadPoolExecutor() as pool:
            results = list(pool.map(lambda i: try_case(i, app, tmp / str(i)), range(CASES)))
    counts = {kind: results.count(kind) for kind in ("clean", "blocked", "migrated")}
    failures = [r for r in results if r not in counts]
    if failures:
        sys.exit("\n".join(failures[:3]) + f"\n{len(failures)} cases failed")
    print(f"ok: {counts}")


main()

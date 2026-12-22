import sys
from pathlib import Path
import duckdb

sys.stdout.reconfigure(encoding="utf-8")
con = duckdb.connect()

for f in sorted(Path("data").rglob("*.csv")):
    con.execute(
        f"CREATE OR REPLACE VIEW t AS SELECT * FROM "
        f"read_csv_auto('{f.as_posix()}', all_varchar=true)"
    )
    rows = con.execute("SELECT count(*) FROM t").fetchone()[0]
    uniq = con.execute("SELECT count(*) FROM (SELECT DISTINCT * FROM t)").fetchone()[0]
    print(f"\n=== {f.name}: {rows} rows, {rows - uniq} exact duplicates ===")
    cols = [c[0] for c in con.execute("DESCRIBE t").fetchall()]
    print(cols)
    for r in con.execute("SELECT * FROM t LIMIT 5").fetchall():
        print(r)
    for c in cols:
        n, nulls = con.execute(
            f'SELECT count(DISTINCT "{c}"), count(*) - count("{c}") FROM t'
        ).fetchone()
        line = f"  {c}: {n} distinct, {nulls} nulls"
        if n <= 30:
            vals = con.execute(f'SELECT "{c}", count(*) FROM t GROUP BY 1 ORDER BY 2 DESC').fetchall()
            line += f" {vals}"
        print(line)
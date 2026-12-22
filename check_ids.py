import duckdb

con = duckdb.connect()
con.execute("CREATE TABLE raw AS SELECT * FROM read_csv_auto('data/orders.csv', all_varchar=true)")
con.execute("CREATE TABLE d AS SELECT DISTINCT * FROM raw")
con.execute("""
CREATE VIEW x AS
SELECT order_id, string_agg(status, '+' ORDER BY status) AS combo
FROM d GROUP BY order_id HAVING count(*) > 1
""")

def show(title, sql):
    print(f"\n=== {title} ===")
    print([c[0] for c in con.execute(sql).description])
    for row in con.fetchall():
        print(row)

show("status vs sign of gmv",
     "SELECT status, sign(CAST(gmv AS DOUBLE)) AS s, count(*) FROM d GROUP BY ALL ORDER BY ALL")
show("repeated ids by status combination",
     "SELECT combo, count(*) FROM x GROUP BY 1 ORDER BY 2 DESC")
show("one example of each combination",
     "SELECT * FROM d WHERE order_id IN (SELECT min(order_id) FROM x GROUP BY combo) ORDER BY order_id, status")
show("timestamp format by source",
     "SELECT source_system, created_at LIKE '%Z' AS has_z, count(*) FROM raw GROUP BY ALL ORDER BY ALL")
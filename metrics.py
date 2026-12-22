import duckdb

con = duckdb.connect()
con.execute("""
CREATE VIEW o AS
WITH r AS (
  SELECT replace(order_id, '-R', '') AS order_id, -sum(gmv) AS refunded
  FROM 'data/clean_orders.parquet' WHERE status = 'REFUNDED' GROUP BY 1)
SELECT c.*, coalesce(r.refunded, 0) AS refunded,
  CASE WHEN hour(created_ist) < 4 THEN 'night' ELSE 'day' END AS period,
  created_ist >= TIMESTAMP '2026-09-28' AS since_launch
FROM 'data/clean_orders.parquet' c LEFT JOIN r USING (order_id)
WHERE c.status = 'DELIVERED'
""")

q = {
"Q1 delivered orders": "SELECT count(*) FROM o",
"Q2 net GMV by city": """SELECT city, round(sum(gmv - refunded), 2) AS net_gmv
  FROM o WHERE since_launch GROUP BY city ORDER BY net_gmv DESC""",
"Q3 night share %": """SELECT round(100.0 * count(*) FILTER (WHERE period = 'night') / count(*), 2)
  FROM o WHERE since_launch""",
"Q4 AOV": "SELECT period, round(avg(gmv), 2) FROM o WHERE since_launch GROUP BY period",
"Q5 on-time %": """SELECT period,
  round(100 * avg(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END), 2)
  FROM o WHERE since_launch GROUP BY period""",
"Q8 night repeat rate %": """WITH c AS (
  SELECT customer_id, count(*) AS n FROM o
  WHERE since_launch AND period = 'night' GROUP BY 1)
  SELECT round(100.0 * count(*) FILTER (WHERE n >= 2) / count(*), 2) FROM c""",
"Q9 refund rate %": """SELECT period, round(100 * sum(refunded) / sum(gmv), 3)
  FROM o WHERE since_launch GROUP BY period""",
"Q10 duplicates removed": "SELECT count(*) - count(DISTINCT order_id) FROM 'data/orders.csv'",
"Q11 raw UTC rows": """SELECT count(*) FROM read_csv_auto('data/orders.csv', all_varchar=true)
  WHERE created_at LIKE '%Z'""",
"Q12 night orders per user": """WITH n AS (
  SELECT customer_id, count(*) AS orders FROM o
  WHERE since_launch AND period = 'night' GROUP BY 1),
  g AS (
  SELECT e.experiment_group, avg(coalesce(n.orders, 0)) AS per_user
  FROM 'data/experiment_assignment.csv' e LEFT JOIN n USING (customer_id) GROUP BY 1)
  SELECT experiment_group, round(per_user, 4),
    round(100 * (per_user / (SELECT per_user FROM g WHERE experiment_group = 'control') - 1), 2) AS lift_pct
  FROM g""",
}

with open("answers.md", "w", encoding="utf-8") as f:
    for name, sql in q.items():
        result = con.execute(sql).fetchall()
        print(name, result)
        f.write(f"## {name}\n\nResult: {result}\n\n```sql\n{sql}\n```\n\n")
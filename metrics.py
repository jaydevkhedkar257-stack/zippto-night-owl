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

# Margin inputs. Assumption: a refund loses the 22% margin on the refunded GMV
NIGHTS = 56  # 28 Sep to 22 Nov
con.execute("""
CREATE VIEW m AS
SELECT o.*, hour(created_ist) AS hr,
  0.22 * (gmv - discount - refunded) + delivery_fee AS net_rev,
  rc.rider_cost_per_order AS rider, 7.0 AS packaging
FROM o JOIN 'data/cost_rider_by_hour.csv' rc ON rc.hour = hour(o.created_ist)
WHERE since_launch
""")
con.execute(f"""
CREATE VIEW store_cost AS
SELECT city, count(*) * {NIGHTS} * 2300.0 AS cost
FROM 'data/stores.csv' WHERE lower(night_enabled::VARCHAR) = 'true' GROUP BY city
""")
print("check last order:", con.execute("SELECT max(created_ist) FROM m").fetchone()[0])
print("check night orders at non-night stores:", con.execute("""
  SELECT count(*) FROM m JOIN 'data/stores.csv' s USING (store_id)
  WHERE hr < 4 AND lower(s.night_enabled::VARCHAR) <> 'true'""").fetchone()[0])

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
"Q6 margin per order": """SELECT period,
  round((sum(net_rev - rider - packaging)
    - CASE WHEN period = 'night' THEN (SELECT sum(cost) FROM store_cost) ELSE 0 END) / count(*), 2)
  FROM m GROUP BY period""",
"Q7 night margin per order by city": """WITH n AS (
  SELECT city, count(*) AS orders, sum(net_rev - rider - packaging) AS contrib
  FROM m WHERE period = 'night' GROUP BY city)
  SELECT city, round((contrib - cost) / orders, 2) AS per_order
  FROM n JOIN store_cost USING (city) ORDER BY per_order""",
"M2 margin by hour band and city": """WITH b AS (
  SELECT city, hr // 4 * 4 AS band, count(*) AS orders, sum(gmv) AS gmv,
    sum(net_rev) AS net_rev, sum(rider) AS rider, sum(packaging) AS packaging
  FROM m GROUP BY 1, 2)
  SELECT city, band, orders, round(gmv / orders, 2), round(net_rev / orders, 2),
    round(rider / orders, 2), round(packaging / orders, 2),
    round(CASE WHEN band = 0 THEN cost ELSE 0 END / orders, 2) AS store,
    round((net_rev - rider - packaging - CASE WHEN band = 0 THEN cost ELSE 0 END) / orders, 2) AS margin
  FROM b JOIN store_cost USING (city) ORDER BY city, band""",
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
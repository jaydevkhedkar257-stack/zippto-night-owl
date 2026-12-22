import duckdb

con = duckdb.connect()
con.execute("CREATE TABLE raw AS SELECT * FROM read_csv_auto('data/orders.csv', all_varchar=true)")

# Standardise city and time; source_system is dropped on purpose
con.execute("""
CREATE TABLE norm AS
SELECT order_id, customer_id, store_id, rider_id,
  CASE lower(trim(city))
    WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
    WHEN 'mumbai' THEN 'Mumbai' WHEN 'bombay' THEN 'Mumbai'
    WHEN 'gurugram' THEN 'Gurugram' WHEN 'gurgaon' THEN 'Gurugram'
    WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd' THEN 'Hyderabad'
  END AS city,
  CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP)
    + CASE WHEN created_at LIKE '%Z' THEN INTERVAL 330 MINUTE ELSE INTERVAL 0 MINUTE END AS created_ist,
  status,
  CAST(gmv AS DOUBLE) AS gmv,
  CAST(discount AS DOUBLE) AS discount,
  CAST(delivery_fee AS DOUBLE) AS delivery_fee,
  promo_code,
  CAST(promised_minutes AS INTEGER) AS promised_minutes,
  CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
  lower(is_test) = 'true' AS is_test
FROM raw
""")
con.execute("CREATE TABLE dedup AS SELECT DISTINCT * FROM norm")
con.execute("""
CREATE TABLE clean AS
SELECT * FROM dedup
WHERE NOT is_test
  AND replace(order_id, '-R', '') NOT IN (SELECT order_id FROM dedup WHERE is_test)
""")

def one(sql):
    return con.execute(sql).fetchone()[0]

print("raw rows:", one("SELECT count(*) FROM raw"))
print("after dedup:", one("SELECT count(*) FROM dedup"))
print("conflicting ids (want 0):", one("SELECT count(*) FROM (SELECT order_id FROM dedup GROUP BY 1 HAVING count(*) > 1)"))
print("unmapped cities (want 0):", one("SELECT count(*) FROM norm WHERE city IS NULL"))
print("test rows removed:", one("SELECT (SELECT count(*) FROM dedup) - (SELECT count(*) FROM clean)"))
print("delivered orders:", one("SELECT count(*) FROM clean WHERE status = 'DELIVERED'"))
print("refunds without delivered parent:", one("""
  SELECT count(*) FROM clean r WHERE r.status = 'REFUNDED' AND NOT EXISTS (
    SELECT 1 FROM clean o WHERE o.status = 'DELIVERED' AND o.order_id = replace(r.order_id, '-R', ''))"""))
print("refunds timed differently from parent:", one("""
  SELECT count(*) FROM clean r JOIN clean o ON o.order_id = replace(r.order_id, '-R', '')
  WHERE r.status = 'REFUNDED' AND r.created_ist <> o.created_ist"""))

con.execute("COPY clean TO 'data/clean_orders.parquet' (FORMAT PARQUET)")
## Q1 delivered orders

Result: [(316981,)]

```sql
SELECT count(*) FROM o
```

## Q2 net GMV by city

Result: [('Bengaluru', 32123771.74), ('Mumbai', 29164027.49), ('Gurugram', 17017372.66), ('Hyderabad', 16815852.52)]

```sql
SELECT city, round(sum(gmv - refunded), 2) AS net_gmv
  FROM o WHERE since_launch GROUP BY city ORDER BY net_gmv DESC
```

## Q3 night share %

Result: [(16.89,)]

```sql
SELECT round(100.0 * count(*) FILTER (WHERE period = 'night') / count(*), 2)
  FROM o WHERE since_launch
```

## Q4 AOV

Result: [('day', 575.3), ('night', 475.08)]

```sql
SELECT period, round(avg(gmv), 2) FROM o WHERE since_launch GROUP BY period
```

## Q5 on-time %

Result: [('night', 80.31), ('day', 66.58)]

```sql
SELECT period,
  round(100 * avg(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END), 2)
  FROM o WHERE since_launch GROUP BY period
```

## Q6 margin per order

Result: [('day', 94.88), ('night', -24.36)]

```sql
SELECT period,
  round((sum(net_rev - rider - packaging)
    - CASE WHEN period = 'night' THEN (SELECT sum(cost) FROM store_cost) ELSE 0 END) / count(*), 2)
  FROM m GROUP BY period
```

## Q7 night margin per order by city

Result: [('Hyderabad', -54.67), ('Gurugram', -53.49), ('Mumbai', -12.34), ('Bengaluru', -4.69)]

```sql
WITH n AS (
  SELECT city, count(*) AS orders, sum(net_rev - rider - packaging) AS contrib
  FROM m WHERE period = 'night' GROUP BY city)
  SELECT city, round((contrib - cost) / orders, 2) AS per_order
  FROM n JOIN store_cost USING (city) ORDER BY per_order
```

## M2 margin by hour band and city

Result: [('Bengaluru', 0, 10070, 477.32, 111.47, 58.0, 7.0, 51.16, -4.69), ('Bengaluru', 4, 1432, 588.09, 139.93, 34.0, 7.0, 0.0, 98.93), ('Bengaluru', 8, 8835, 571.19, 135.77, 34.0, 7.0, 0.0, 94.77), ('Bengaluru', 12, 10203, 583.43, 138.3, 34.0, 7.0, 0.0, 97.3), ('Bengaluru', 16, 14848, 570.18, 135.59, 34.0, 7.0, 0.0, 94.59), ('Bengaluru', 20, 13361, 572.92, 136.21, 36.97, 7.0, 0.0, 92.24), ('Gurugram', 0, 5239, 471.39, 109.85, 58.0, 7.0, 98.34, -53.49), ('Gurugram', 4, 789, 566.05, 134.37, 34.0, 7.0, 0.0, 93.37), ('Gurugram', 8, 4624, 577.69, 137.03, 34.0, 7.0, 0.0, 96.03), ('Gurugram', 12, 5479, 579.77, 137.5, 34.0, 7.0, 0.0, 96.5), ('Gurugram', 16, 7915, 577.15, 137.15, 34.0, 7.0, 0.0, 96.15), ('Gurugram', 20, 6963, 577.26, 137.3, 37.0, 7.0, 0.0, 93.3), ('Hyderabad', 0, 5061, 478.21, 112.12, 58.0, 7.0, 101.8, -54.67), ('Hyderabad', 4, 768, 583.84, 139.57, 34.0, 7.0, 0.0, 98.57), ('Hyderabad', 8, 4755, 568.55, 134.8, 34.0, 7.0, 0.0, 93.8), ('Hyderabad', 12, 5435, 575.25, 136.84, 34.0, 7.0, 0.0, 95.84), ('Hyderabad', 16, 7749, 575.16, 136.73, 34.0, 7.0, 0.0, 95.73), ('Hyderabad', 20, 6874, 578.63, 137.59, 36.97, 7.0, 0.0, 93.61), ('Mumbai', 0, 8973, 472.94, 110.08, 58.0, 7.0, 57.42, -12.34), ('Mumbai', 4, 1340, 568.59, 135.09, 34.0, 7.0, 0.0, 94.09), ('Mumbai', 8, 8002, 574.57, 136.58, 34.0, 7.0, 0.0, 95.58), ('Mumbai', 12, 9387, 577.48, 137.02, 34.0, 7.0, 0.0, 96.02), ('Mumbai', 16, 13445, 572.14, 136.15, 34.0, 7.0, 0.0, 95.15), ('Mumbai', 20, 12179, 577.52, 137.12, 36.98, 7.0, 0.0, 93.15)]

```sql
WITH b AS (
  SELECT city, hr // 4 * 4 AS band, count(*) AS orders, sum(gmv) AS gmv,
    sum(net_rev) AS net_rev, sum(rider) AS rider, sum(packaging) AS packaging
  FROM m GROUP BY 1, 2)
  SELECT city, band, orders, round(gmv / orders, 2), round(net_rev / orders, 2),
    round(rider / orders, 2), round(packaging / orders, 2),
    round(CASE WHEN band = 0 THEN cost ELSE 0 END / orders, 2) AS store,
    round((net_rev - rider - packaging - CASE WHEN band = 0 THEN cost ELSE 0 END) / orders, 2) AS margin
  FROM b JOIN store_cost USING (city) ORDER BY city, band
```

## Q8 night repeat rate %

Result: [(85.72,)]

```sql
WITH c AS (
  SELECT customer_id, count(*) AS n FROM o
  WHERE since_launch AND period = 'night' GROUP BY 1)
  SELECT round(100.0 * count(*) FILTER (WHERE n >= 2) / count(*), 2) FROM c
```

## Q9 refund rate %

Result: [('day', 1.81), ('night', 2.719)]

```sql
SELECT period, round(100 * sum(refunded) / sum(gmv), 3)
  FROM o WHERE since_launch GROUP BY period
```

## Q10 duplicates removed

Result: [(3702,)]

```sql
SELECT count(*) - count(DISTINCT order_id) FROM 'data/orders.csv'
```

## Q11 raw UTC rows

Result: [(102224,)]

```sql
SELECT count(*) FROM read_csv_auto('data/orders.csv', all_varchar=true)
  WHERE created_at LIKE '%Z'
```

## Q12 night orders per user

Result: [('control', 0.6501, 0.0), ('free_delivery', 0.7467, 14.85)]

```sql
WITH n AS (
  SELECT customer_id, count(*) AS orders FROM o
  WHERE since_launch AND period = 'night' GROUP BY 1),
  g AS (
  SELECT e.experiment_group, avg(coalesce(n.orders, 0)) AS per_user
  FROM 'data/experiment_assignment.csv' e LEFT JOIN n USING (customer_id) GROUP BY 1)
  SELECT experiment_group, round(per_user, 4),
    round(100 * (per_user / (SELECT per_user FROM g WHERE experiment_group = 'control') - 1), 2) AS lift_pct
  FROM g
```


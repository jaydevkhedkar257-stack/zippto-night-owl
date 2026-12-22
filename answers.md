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

Result: [('day', 66.58), ('night', 80.31)]

```sql
SELECT period,
  round(100 * avg(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END), 2)
  FROM o WHERE since_launch GROUP BY period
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

Result: [('night', 2.719), ('day', 1.81)]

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


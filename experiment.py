"""M4: free night delivery vs control. Run from the repo root after clean.py."""
from math import sqrt
from statistics import NormalDist, mean, variance

import duckdb

con = duckdb.connect()
LAUNCH = "TIMESTAMP '2026-09-28'"

# Delivered orders with refunds and margin (store cost left out, same in both groups)
con.execute("""
CREATE VIEW o AS
WITH r AS (
  SELECT replace(order_id, '-R', '') AS order_id, -sum(gmv) AS refunded
  FROM 'data/clean_orders.parquet' WHERE status = 'REFUNDED' GROUP BY 1)
SELECT c.*, hour(c.created_ist) < 4 AS night,
  CAST(0.22 * (c.gmv - c.discount - coalesce(r.refunded, 0)) + c.delivery_fee
    - rc.rider_cost_per_order - 7.0 AS DOUBLE) AS margin
FROM 'data/clean_orders.parquet' c
LEFT JOIN r USING (order_id)
JOIN 'data/cost_rider_by_hour.csv' rc ON rc.hour = hour(c.created_ist)
WHERE c.status = 'DELIVERED'
""")

# One row per assigned user, including users with no orders
users = con.execute(f"""
WITH a AS (
  SELECT customer_id,
    count(*) FILTER (WHERE night AND created_ist >= {LAUNCH}) AS night_orders,
    count(*) FILTER (WHERE NOT night AND created_ist >= {LAUNCH}) AS day_orders,
    coalesce(sum(gmv) FILTER (WHERE night AND created_ist >= {LAUNCH}), 0) AS night_gmv,
    coalesce(sum(margin) FILTER (WHERE night AND created_ist >= {LAUNCH}), 0) AS night_margin,
    coalesce(sum(margin) FILTER (WHERE NOT night AND created_ist >= {LAUNCH}), 0) AS day_margin,
    count(*) FILTER (WHERE created_ist < {LAUNCH}) AS pre_orders
  FROM o GROUP BY 1)
SELECT e.customer_id, e.experiment_group AS grp, c.city,
  date_diff('day', CAST(c.signup_date AS DATE), DATE '2026-09-28') AS tenure_days,
  coalesce(a.night_orders, 0), coalesce(a.day_orders, 0), coalesce(a.night_gmv, 0),
  coalesce(a.night_margin, 0), coalesce(a.day_margin, 0), coalesce(a.pre_orders, 0)
FROM 'data/experiment_assignment.csv' e
JOIN 'data/customers.csv' c USING (customer_id)
LEFT JOIN a USING (customer_id)
""").fetchall()

keys = ["id", "grp", "city", "tenure", "night", "day", "night_gmv",
        "night_margin", "day_margin", "pre"]
users = [dict(zip(keys, row)) for row in users]
T = [u for u in users if u["grp"] == "free_delivery"]
C = [u for u in users if u["grp"] == "control"]

lines = []


def out(text=""):
    print(text)
    lines.append(text)


def compare(name, t, c):
    """Difference in means (free - control), 95% CI and two-sided p-value."""
    mt, mc = mean(t), mean(c)
    se = sqrt(variance(t) / len(t) + variance(c) / len(c))
    d = mt - mc
    p = 2 * (1 - NormalDist().cdf(abs(d / se))) if se else 1.0
    out(f"| {name} | {mc:.4f} | {mt:.4f} | {d:+.4f} | {d - 1.96 * se:+.4f} to {d + 1.96 * se:+.4f} | {p:.4f} |")


def header(title):
    out(f"\n## {title}\n")
    out("| Measure | Control | Free | Difference | 95% CI | p |")
    out("|---|---|---|---|---|---|")


n = len(T) + len(C)
z = (len(T) - n / 2) / sqrt(n / 4)
out(f"Users: control {len(C)}, free {len(T)}. 50/50 split p = {2 * (1 - NormalDist().cdf(abs(z))):.4f}")

header("Balance check (before the experiment)")
for city in sorted({u["city"] for u in users}):
    compare(f"Share in {city}", [float(u["city"] == city) for u in T], [float(u["city"] == city) for u in C])
compare("Days since signup", [u["tenure"] for u in T], [u["tenure"] for u in C])
compare("Orders before launch", [u["pre"] for u in T], [u["pre"] for u in C])

header("Effects since launch (per assigned user)")
compare("Conversion (1+ night order)", [float(u["night"] > 0) for u in T], [float(u["night"] > 0) for u in C])
compare("Night orders", [u["night"] for u in T], [u["night"] for u in C])
compare("Day orders", [u["day"] for u in T], [u["day"] for u in C])
compare("Night margin (Rs)", [u["night_margin"] for u in T], [u["night_margin"] for u in C])
compare("Day margin (Rs)", [u["day_margin"] for u in T], [u["day_margin"] for u in C])
compare("Total margin (Rs)", [u["night_margin"] + u["day_margin"] for u in T],
        [u["night_margin"] + u["day_margin"] for u in C])


# AOV is a ratio (GMV / orders) and users were randomised, so use the delta method
def ratio(group):
    orders = mean(u["night"] for u in group)
    r = mean(u["night_gmv"] for u in group) / orders
    return r, variance([(u["night_gmv"] - r * u["night"]) / orders for u in group]) / len(group)


(rt, vt), (rc_, vc) = ratio(T), ratio(C)
d, se = rt - rc_, sqrt(vt + vc)
out(f"\nNight AOV: control {rc_:.2f}, free {rt:.2f}, difference {d:+.2f} "
    f"(95% CI {d - 1.96 * se:+.2f} to {d + 1.96 * se:+.2f}, p = {2 * (1 - NormalDist().cdf(abs(d / se))):.4f})")

out("\n## Average delivery fee charged since launch\n")
for grp, night, fee in con.execute(f"""
  SELECT e.experiment_group, o.night, round(avg(o.delivery_fee), 2)
  FROM o JOIN 'data/experiment_assignment.csv' e USING (customer_id)
  WHERE o.created_ist >= {LAUNCH} GROUP BY 1, 2 ORDER BY 1, 2""").fetchall():
    out(f"- {grp}, {'night' if night else 'day'}: Rs {fee}")

# Novelty: night orders per user for each week since launch
weekly = {}
for cid, week, k in con.execute(f"""
  SELECT customer_id, date_diff('day', DATE '2026-09-28', CAST(created_ist AS DATE)) // 7, count(*)
  FROM o WHERE night AND created_ist >= {LAUNCH} GROUP BY 1, 2""").fetchall():
    weekly.setdefault(cid, {})[week] = k

header("Novelty check: night orders per user by week")
for w in range(8):
    compare(f"Week {w + 1}", [weekly.get(u["id"], {}).get(w, 0) for u in T],
            [weekly.get(u["id"], {}).get(w, 0) for u in C])


def slope(u):
    return sum((w - 3.5) * weekly.get(u["id"], {}).get(w, 0) for w in range(8)) / 42


header("Is the lift fading? (change in night orders per user per week)")
compare("Weekly trend", [slope(u) for u in T], [slope(u) for u in C])

with open("experiment.md", "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
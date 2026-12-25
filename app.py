"""Zippto Night Owl dashboard (M5). Run: streamlit run app.py"""
from datetime import date, timedelta

import duckdb
import streamlit as st

LAUNCH = date(2026, 9, 28)
START = date(2026, 8, 3)

st.set_page_config(page_title="Zippto Night Owl", layout="wide")


@st.cache_data
def load():
    # Store cost: 2,300 x 7 nights per night store per week since launch,
    # shared equally across that store-week's night orders
    return duckdb.connect().execute("""
    WITH r AS (
      SELECT replace(order_id, '-R', '') AS order_id, -sum(gmv) AS refunded
      FROM 'data/clean_orders.parquet' WHERE status = 'REFUNDED' GROUP BY 1),
    o AS (
      SELECT c.order_id, c.customer_id, c.store_id, c.city, c.gmv,
        coalesce(r.refunded, 0) AS refunded,
        CAST(c.created_ist AS DATE) AS day, hour(c.created_ist) AS hour,
        date_diff('day', DATE '2026-08-03', CAST(c.created_ist AS DATE)) // 7 AS wk,
        CAST(0.22 * (c.gmv - c.discount - coalesce(r.refunded, 0)) + c.delivery_fee
          - rc.rider_cost_per_order - 7.0 AS DOUBLE) AS contrib,
        CASE WHEN c.delivered_minutes <= c.promised_minutes THEN 1.0 ELSE 0.0 END AS on_time,
        e.experiment_group AS grp,
        lower(s.night_enabled::VARCHAR) = 'true' AS night_store
      FROM 'data/clean_orders.parquet' c
      LEFT JOIN r USING (order_id)
      JOIN 'data/cost_rider_by_hour.csv' rc ON rc.hour = hour(c.created_ist)
      JOIN 'data/stores.csv' s ON s.store_id = c.store_id
      LEFT JOIN 'data/experiment_assignment.csv' e ON e.customer_id = c.customer_id
      WHERE c.status = 'DELIVERED')
    SELECT *,
      CASE WHEN hour < 4 AND night_store AND day >= DATE '2026-09-28'
        THEN 16100.0 / count(*) OVER (PARTITION BY store_id, wk, hour < 4) ELSE 0 END AS store_cost
    FROM o
    """).df()


df = load()
df["band"] = (df["hour"] // 4 * 4).map(lambda h: f"{h:02d}:00-{h + 4:02d}:00")
df["week"] = df["wk"].map(lambda w: START + timedelta(weeks=int(w)))

st.title("Zippto Night Owl")
st.caption("Delivered orders, IST. Night is 00:00-04:00. Margin includes night store cost.")

with st.sidebar:
    weeks = sorted(df["week"].unique())
    first, last = st.select_slider("Weeks (starting Monday)", weeks, (LAUNCH, weeks[-1]))
    filters = {}
    for label, col in [("City", "city"), ("Hour band", "band"), ("Experiment group", "grp")]:
        options = sorted(df[col].dropna().unique())
        filters[col] = st.multiselect(label, options, options)

sel = df[(df["week"] >= first) & (df["week"] <= last)]
for col, chosen in filters.items():
    sel = sel[sel[col].isin(chosen)]

if sel.empty:
    st.warning("No orders match these filters. Select more cities, hours, groups or weeks.")
    st.stop()


def summarise(data, by):
    """One row of measures for each value of `by`."""
    g = data.groupby(by)
    t = g.agg(orders=("order_id", "size"), gmv=("gmv", "sum"), contrib=("contrib", "sum"),
              store_cost=("store_cost", "sum"), on_time=("on_time", "mean"))
    per_customer = data.groupby([by, "customer_id"]).size()
    t["AOV"] = t["gmv"] / t["orders"]
    t["Margin per order"] = (t["contrib"] - t["store_cost"]) / t["orders"]
    t["Repeat rate %"] = (per_customer >= 2).groupby(level=0).mean() * 100
    t["On-time %"] = t["on_time"] * 100
    t = t.rename(columns={"orders": "Orders", "gmv": "GMV"})
    return t[["Orders", "GMV", "AOV", "Margin per order", "Repeat rate %", "On-time %"]].round(2)


total = summarise(sel.assign(all="All"), "all").iloc[0]
cols = st.columns(3) + st.columns(3)
for box, (name, value) in zip(cols, total.items()):
    if name in ("GMV", "AOV", "Margin per order"):
        text = f"₹{value:,.2f}"
    elif name == "Orders":
        text = f"{int(value):,}"
    else:
        text = f"{value:.2f}%"
    box.metric(name, text)

st.subheader("Night and day by week")
measure = st.selectbox("Measure", list(total.index), index=3)
period = sel.assign(period=sel["hour"].map(lambda h: "Night" if h < 4 else "Day"))
trend = {p: summarise(g, "week")[measure] for p, g in period.groupby("period")}
st.line_chart(trend)

st.subheader("Drill down")
st.write("Pick a city, then a store, to see its hours.")
st.dataframe(summarise(sel, "city"), width="stretch")
city = st.selectbox("City to open", ["None"] + sorted(sel["city"].unique()))
if city != "None":
    in_city = sel[sel["city"] == city]
    st.dataframe(summarise(in_city, "store_id"), width="stretch")
    store = st.selectbox("Store to open", ["None"] + sorted(in_city["store_id"].unique()))
    if store != "None":
        st.dataframe(summarise(in_city[in_city["store_id"] == store], "hour"), width="stretch")
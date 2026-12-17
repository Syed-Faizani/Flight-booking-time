"""Dashboard: how does a route's fare change as departure gets closer?

    streamlit run app.py
"""
import datetime

import duckdb
import plotly.express as px
import streamlit as st

import cloud

st.set_page_config(page_title="When to book a flight", layout="wide")


TABLES = ["run_info", "fare_by_days_before", "price_index", "best_window_kpi",
          "rejected_summary", "model_results", "model_by_days"]


def read(path):
    return duckdb.sql(f"SELECT * FROM read_parquet('{path.as_posix()}')").df()


def saved_copy(table):
    """A copy kept on this computer from an earlier run or read."""
    key = f"gold/{table}/{table}.parquet"
    for folder in [cloud.ROOT / "work" / "download", cloud.ROOT / "cloud"]:
        if (folder / key).exists():
            return folder / key
    raise FileNotFoundError(key)


@st.cache_data(show_spinner="Reading the gold tables from the cloud...")
def load_all():
    now = datetime.datetime.now().strftime("%H:%M:%S")
    try:
        return {t: read(cloud.download("gold", t)) for t in TABLES}, None, now
    except Exception as error:
        if not cloud.BUCKET:
            raise
        return {t: read(saved_copy(t)) for t in TABLES}, str(error), now


try:
    tables, cloud_error, read_at = load_all()
except Exception as error:
    st.error(f"No results found. Run the pipeline first (see README).\n\n{error}")
    st.stop()

info = tables["run_info"].iloc[0]
fares = tables["fare_by_days_before"]
index = tables["price_index"]
kpi = tables["best_window_kpi"]


def gold(table):
    return tables[table]


st.title("When is the cheapest time to book a flight?")
st.caption("How a route's fare changes as the departure date comes closer. "
           "One-way US flights, Expedia data, 2022.")
if cloud_error:
    st.warning(f"The cloud could not be reached. Showing the copy saved on this computer.\n\n{cloud_error}")
elif cloud.BUCKET:
    st.success(f"Live from AWS S3:  s3://{cloud.BUCKET}/flights/gold/  (read at {read_at})")
else:
    st.info("Reading from the local folder ./cloud (stand-in for a cloud bucket).")
if st.button("Reload from cloud"):
    st.cache_data.clear()
    st.rerun()
if info.is_sample:
    st.warning("SAMPLE DATA: these fares are invented to show that the code works. "
               "They are not a finding.")

names = fares.drop_duplicates("route").set_index("route")


def full_name(route):
    row = names.loc[route]
    return f"{route}:  {row.origin_name}  →  {row.destination_name}"


route = st.selectbox("Route", sorted(names.index), format_func=full_name)

prices, compare, quality, ml = st.tabs(
    ["Fare before departure", "All routes compared", "Data quality", "ML model"])

with prices:
    mine = kpi[(kpi.route == route)].set_index("scope")
    if "all flights" in mine.index:
        best = mine.loc["all flights"]
        a, b, c = st.columns(3)
        a.metric("Cheapest week before departure", f"Week {int(best.cheapest_week)}",
                 help="Week 1 = the last 0 to 6 days")
        b.metric("Last week costs more by", f"{best.last_week_premium_pct:.1f}%")
        if "fully observed" in mine.index:
            c.metric("Same, fully observed flights only",
                     f"{mine.loc['fully observed'].last_week_premium_pct:.1f}%",
                     help="A check that missing observations do not cause the result")

    st.subheader("Price index by week (1.00 = the flight's own average)")
    chart = px.line(index[index.route == route], x="weeks_before", y="price_index",
                    color="scope", markers=True,
                    labels={"weeks_before": "Weeks before departure (departure is on the right)",
                            "price_index": "Price index", "scope": "Flights"})
    chart.update_xaxes(autorange="reversed", dtick=1)
    st.plotly_chart(chart)

    st.subheader("Median fare by days before departure")
    chart = px.line(fares[fares.route == route], x="days_before", y="median_fare",
                    hover_data={"origin_name": True, "destination_name": True},
                    labels={"days_before": "Days before departure (departure is on the right)",
                            "median_fare": "Median fare (USD)"})
    chart.update_xaxes(autorange="reversed")
    st.plotly_chart(chart)
    st.caption("This simple median mixes cheap and expensive seasons. "
               "The price index above compares each flight with itself.")

with compare:
    st.subheader("How much more does the last week cost than the cheapest week?")
    order = (kpi[kpi.scope == "all flights"]
             .sort_values("last_week_premium_pct", ascending=False).route.tolist())
    chart = px.bar(kpi, x="route", y="last_week_premium_pct", color="scope", barmode="group",
                   text_auto=".1f", category_orders={"route": order},
                   labels={"route": "Route", "scope": "Flights",
                           "last_week_premium_pct": "Extra cost in the last week (%)"})
    st.plotly_chart(chart)

with quality:
    a, b, c = st.columns(3)
    a.metric("Bronze rows", f"{info.bronze_rows:,}")
    b.metric("Silver rows (passed)", f"{info.silver_rows:,}")
    c.metric("Quarantined", f"{info.quarantine_rows:,}")
    st.dataframe(gold("rejected_summary"), hide_index=True)
    st.caption(f"Source file: {info.source_file}. Last run: {info.run_at}.")

with ml:
    try:
        st.write("Average error in US dollars (MAE). Lower is better.")
        st.dataframe(gold("model_results"), hide_index=True)
        by_days = gold("model_by_days")
        chart = px.line(by_days[by_days.route == route], x="days_before",
                        y=["actual", "predicted"],
                        labels={"days_before": "Days before departure", "value": "Median fare (USD)",
                                "variable": ""})
        chart.update_xaxes(autorange="reversed")
        st.plotly_chart(chart)
    except Exception:
        st.info("No model results yet. Run:  python train_model.py")

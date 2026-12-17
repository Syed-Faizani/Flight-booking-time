"""Raw flight data -> BRONZE -> SILVER -> GOLD in the cloud -> ML model.

    python run_pipeline.py                              demo with invented sample data
    python run_pipeline.py data/itineraries.csv         the full Kaggle file (31 GB)
    python run_pipeline.py data/bronze_routes.parquet   an already extracted 6-route file
    python run_pipeline.py s3://bucket/path/file.parquet   read the input from the cloud

Tool for all processing: DuckDB (SQL run from Python).
Where files are stored: see cloud.py.
"""
import datetime
import pathlib
import sys

import duckdb

import cloud
import make_sample_data
import train_model

ROOT = pathlib.Path(__file__).parent
WORK = ROOT / "work"  # temporary files on this computer
ROUTES = ["ATL-MIA", "MIA-ATL", "JFK-LAX", "LAX-JFK", "ORD-DEN", "DEN-ORD"]
MAX_DURATION_MINUTES = 24 * 60

con = duckdb.connect()


def q(path):
    """A file path written safely inside SQL."""
    return "'" + pathlib.Path(path).as_posix().replace("'", "''") + "'"


def count(table):
    return con.execute(f"SELECT COUNT(*) FROM {table}").fetchall()[0][0]


def save(query, layer, table):
    """Run a query, write the result as Parquet and upload it to the cloud."""
    local = WORK / f"{table}.parquet"
    con.execute(f"COPY ({query}) TO {q(local)} (FORMAT parquet, COMPRESSION zstd)")
    where = cloud.upload(local, layer, table)
    rows = count(q(local))
    print(f"    {table:<26} {rows:>10,} rows  ->  {where}")
    return rows


def load(layer, table, name):
    """Read a file back from the cloud as a DuckDB view."""
    path = cloud.download(layer, table)
    con.execute(f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM read_parquet({q(path)})")


# ---------------------------------------------------------------- BRONZE
def make_bronze(source):
    print("\nSTEP 1  BRONZE: keep the data as received (text), 6 routes only")
    if source.suffix == ".parquet":
        reader = f"read_parquet({q(source)})"
    else:
        reader = f"read_csv({q(source)}, header=true, all_varchar=true)"
    routes = ", ".join(f"'{r}'" for r in ROUTES)
    save(f"""SELECT * FROM {reader}
             WHERE startingAirport || '-' || destinationAirport IN ({routes})""",
         "bronze", "flights")
    # The other sources also land in bronze first, unchanged.
    for name in ["airports", "us_holidays"]:
        csv = ROOT / "reference" / f"{name}.csv"
        save(f"SELECT * FROM read_csv({q(csv)}, header=true, all_varchar=true)",
             "bronze", name)


# ---------------------------------------------------------------- SILVER
def make_silver():
    print("\nSTEP 2  SILVER: set data types, check every row, add airport names and holidays")
    load("bronze", "flights", "bronze_flights")
    load("bronze", "airports", "airports")
    load("bronze", "us_holidays", "holidays")

    # Validation rules. A row that breaks a rule is kept in quarantine with the reason.
    # These are example rules: a company (or you) can change them here.
    con.execute(f"""
    CREATE OR REPLACE TABLE checked AS
    WITH typed AS (
        SELECT legId,
               TRY_CAST(searchDate AS DATE)          AS searchDate,
               TRY_CAST(flightDate AS DATE)          AS flightDate,
               startingAirport, destinationAirport,
               TRY_CAST(totalFare AS DOUBLE)         AS totalFare,
               TRY_CAST(baseFare AS DOUBLE)          AS baseFare,
               TRY_CAST(isNonStop AS BOOLEAN)        AS isNonStop,
               TRY_CAST(isBasicEconomy AS BOOLEAN)   AS isBasicEconomy,
               -- travelDuration looks like PT2H29M or P1DT3H
               coalesce(TRY_CAST(regexp_extract(travelDuration, '(\\d+)D', 1) AS INTEGER), 0) * 1440
             + coalesce(TRY_CAST(regexp_extract(travelDuration, '(\\d+)H', 1) AS INTEGER), 0) * 60
             + coalesce(TRY_CAST(regexp_extract(travelDuration, '(\\d+)M', 1) AS INTEGER), 0) AS duration_min
        FROM bronze_flights
    )
    SELECT *,
           CASE
             WHEN legId IS NULL OR searchDate IS NULL OR flightDate IS NULL THEN 'missing id or date'
             WHEN totalFare IS NULL OR totalFare <= 0 THEN 'fare missing or not positive'
             WHEN totalFare > 10000                   THEN 'fare above 10,000 USD'
             WHEN baseFare > totalFare                THEN 'base fare above total fare'
             WHEN flightDate < searchDate             THEN 'flight date before search date'
             WHEN duration_min <= 0 OR duration_min > {MAX_DURATION_MINUTES} THEN 'duration out of range'
             WHEN isNonStop IS NULL OR isBasicEconomy IS NULL THEN 'unreadable yes/no value'
           END AS reject_reason
    FROM typed
    """)

    good = save("""
        SELECT c.* EXCLUDE (reject_reason),
               c.startingAirport || '-' || c.destinationAirport AS route,
               o.name AS origin_name,
               d.name AS destination_name,
               datediff('day', c.searchDate, c.flightDate)      AS days_before,
               h.date IS NOT NULL                               AS is_holiday
        FROM checked c
        LEFT JOIN airports o ON o.code = c.startingAirport
        LEFT JOIN airports d ON d.code = c.destinationAirport
        LEFT JOIN holidays h ON CAST(h.date AS DATE) = c.flightDate
        WHERE c.reject_reason IS NULL""", "silver", "flights")
    bad = save("SELECT * FROM checked WHERE reject_reason IS NOT NULL",
               "quarantine", "flights")

    total = count("bronze_flights")
    if total != good + bad:
        raise SystemExit(f"Row counts do not match: {total} != {good} + {bad}")
    print(f"    check passed: {total:,} = {good:,} good + {bad:,} quarantined")
    return total, good, bad


# ---------------------------------------------------------------- GOLD
def make_gold(source_name, total, good, bad):
    print("\nSTEP 3  GOLD: the answers to 'how does the fare change before departure?'")
    load("silver", "flights", "silver")

    save("""SELECT route, any_value(origin_name) AS origin_name,
                   any_value(destination_name) AS destination_name,
                   days_before, median(totalFare) AS median_fare,
                   avg(totalFare) AS avg_fare, count(*) AS fares
            FROM silver GROUP BY route, days_before ORDER BY route, days_before""",
         "gold", "fare_by_days_before")

    # Price index = fare / average fare of the SAME flight. 1.00 = that flight's usual price.
    # It is calculated twice: for all flights, and only for departures whose whole
    # booking window could have been observed.
    con.execute("""
    CREATE OR REPLACE TABLE price_index AS
    WITH limits AS (
        SELECT min(searchDate) + CAST(max(days_before) AS INTEGER) AS first_full,
               max(searchDate) AS last_full
        FROM silver
    ),
    scoped AS (
        SELECT 'all flights' AS scope, * FROM silver
        UNION ALL
        SELECT 'fully observed' AS scope, silver.* FROM silver, limits
        WHERE flightDate BETWEEN first_full AND last_full
    ),
    flight AS (
        SELECT scope, legId, flightDate, route, avg(totalFare) AS flight_avg
        FROM scoped
        GROUP BY scope, legId, flightDate, route
        HAVING count(DISTINCT days_before // 7) >= 2   -- seen in at least 2 different weeks
    )
    SELECT s.scope, s.route, s.days_before // 7 + 1 AS weeks_before,
           avg(s.totalFare / f.flight_avg) AS price_index, count(*) AS fares
    FROM scoped s
    JOIN flight f USING (scope, legId, flightDate, route)
    GROUP BY s.scope, s.route, weeks_before
    HAVING count(*) >= 30
    """)
    save("SELECT * FROM price_index ORDER BY scope, route, weeks_before", "gold", "price_index")

    save("""
        SELECT scope, route, cheapest_week, cheapest_index, last_week_index,
               round(100 * (last_week_index / cheapest_index - 1), 1) AS last_week_premium_pct
        FROM (SELECT scope, route,
                     arg_min(weeks_before, price_index) AS cheapest_week,
                     min(price_index) AS cheapest_index,
                     max(price_index) FILTER (WHERE weeks_before = 1) AS last_week_index
              FROM price_index GROUP BY scope, route)
        ORDER BY scope, route""", "gold", "best_window_kpi")

    save("""SELECT reject_reason AS reason, count(*) AS rows_rejected
            FROM checked WHERE reject_reason IS NOT NULL GROUP BY reject_reason""",
         "gold", "rejected_summary")

    is_sample = con.execute("SELECT bool_or(legId LIKE 'SAMPLE-%') FROM silver").fetchall()[0][0]
    name = source_name.replace("'", "''")
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    save(f"""SELECT '{name}' AS source_file, {bool(is_sample)} AS is_sample,
                    {total} AS bronze_rows, {good} AS silver_rows,
                    {bad} AS quarantine_rows, '{now}' AS run_at""", "gold", "run_info")


def main():
    WORK.mkdir(exist_ok=True)
    argument = sys.argv[1] if len(sys.argv) > 1 else None
    if argument and argument.startswith("s3://"):
        print(f"Reading the input from the cloud: {argument}")
        source, source_name = cloud.fetch_input(argument), argument
    elif argument:
        source = pathlib.Path(argument)
        source_name = source.name
        if not source.exists():
            raise SystemExit(f"File not found: {source}")
    else:
        if cloud.BUCKET:
            raise SystemExit("A cloud bucket is configured. Give the data file, so that invented "
                             "sample data never overwrites your real results.")
        source = make_sample_data.main()
        source_name = source.name
        print("No file given: using INVENTED sample data (demo only).")

    where = f"AWS S3 bucket '{cloud.BUCKET}'" if cloud.BUCKET else "dummy cloud folder ./cloud"
    print(f"Source: {source_name}\nCloud : {where}")

    make_bronze(source)
    total, good, bad = make_silver()
    make_gold(source_name, total, good, bad)
    print("\nSTEP 4  MACHINE LEARNING: predict the fare and compare with a simple baseline")
    train_model.main()
    print("\nDone. Open the dashboard with:  streamlit run app.py")


if __name__ == "__main__":
    main()

"""MACHINE LEARNING: predict a fare from what a traveller knows before booking.

Model    : gradient boosting (scikit-learn)
Baseline : median fare for the same route and days before departure
Split    : by date. Learn from earlier departures, test on the last 35 days.
Score    : MAE, the average error in US dollars (lower is better)

Runs as step 4 of run_pipeline.py, or alone:  python train_model.py
"""
import pathlib

import duckdb
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

import cloud

# Not used on purpose: baseFare (part of the answer) and the price index (made from the answer).
FEATURES = ["route", "days_before", "weekday", "nonstop", "basic_economy", "holiday"]


def main():
    silver = cloud.download("silver", "flights")
    df = duckdb.execute(f"""
        SELECT route, searchDate, flightDate, days_before,
               dayofweek(flightDate)   AS weekday,
               isNonStop::INT          AS nonstop,
               isBasicEconomy::INT     AS basic_economy,
               is_holiday::INT         AS holiday,
               totalFare
        FROM read_parquet('{pathlib.Path(silver).as_posix()}')
        ORDER BY flightDate, searchDate, route, legId, totalFare  -- same order, same model
    """).df()
    df["route"] = df["route"].astype("category")

    last_day = df.searchDate.max()
    cut = last_day - pd.Timedelta(days=34)  # 1 Sep 2022 for the Expedia data
    df = df[df.flightDate <= last_day]
    train, test = df[df.flightDate < cut], df[df.flightDate >= cut].copy()
    if train.empty or test.empty:
        print("    not enough dates to train and test, model skipped")
        return

    base = train.groupby(["route", "days_before"], observed=True).totalFare.median()
    test = test.join(base.rename("baseline"), on=["route", "days_before"])
    test["baseline"] = test["baseline"].fillna(train.totalFare.median())

    model = HistGradientBoostingRegressor(
        loss="absolute_error", categorical_features="from_dtype", random_state=42)
    model.fit(train[FEATURES], train.totalFare)
    test["model"] = model.predict(test[FEATURES])

    errors = test[["baseline", "model"]].sub(test.totalFare, axis=0).abs()
    results = errors.groupby(test.route.astype(str)).mean()
    results.loc["ALL"] = errors.mean()
    results = results.round(2).rename_axis("route").reset_index()
    results.columns = ["route", "baseline_mae_usd", "model_mae_usd"]

    by_days = (test.assign(route=test.route.astype(str))
               .groupby(["route", "days_before"])[["totalFare", "model"]]
               .median().reset_index()
               .rename(columns={"totalFare": "actual", "model": "predicted"}))

    work = cloud.ROOT / "work"
    work.mkdir(exist_ok=True)
    for table, frame in [("model_results", results), ("model_by_days", by_days)]:
        local = work / f"{table}.parquet"
        duckdb.sql("SELECT * FROM frame").write_parquet(str(local))
        cloud.upload(local, "gold", table)

    print(f"    learned from {len(train):,} rows, tested on {len(test):,} rows "
          f"(departures from {cut:%d %b %Y})")
    print(results.to_string(index=False))


if __name__ == "__main__":
    main()

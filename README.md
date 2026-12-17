# When is the cheapest time to book a flight?

This project shows **how the fare on a flight route changes as the departure date gets closer**, and from that, when it is cheapest to book.

Individual portfolio project, Big Data and Business Intelligence, SRH University Leipzig.

![Architecture](docs/architecture.png)

## Run it (Windows, Python 3.10 or newer)

```
python -m pip install -r requirements.txt
python run_pipeline.py
python -m streamlit run app.py
```

With no file name, the pipeline makes **invented sample data**, so anyone can try it. The dashboard says so on screen. Sample results are not findings.

With real data:

```
python run_pipeline.py data\itineraries.csv
python run_pipeline.py data\bronze_routes.parquet
```

## What each step does

| Step | Tool | What happens | Code |
|---|---|---|---|
| Bronze | DuckDB | Keeps the 6 routes and the two reference files as received, as text | `make_bronze` |
| Silver | DuckDB | Sets data types, checks every row, adds `days_before`, airport names and a holiday flag. Failed rows go to quarantine with a reason | `make_silver` |
| Gold | DuckDB | Median fare by days before departure, price index by week, cheapest week per route | `make_gold` |
| ML | scikit-learn | Predicts the fare and compares the error with a median baseline | `train_model.py` |
| Dashboard | Streamlit, Plotly | Shows the gold tables | `app.py` |

The **price index** is a fare divided by the average fare of the same flight. It stops expensive and cheap seasons from being mixed up. It is computed for all flights and again for fully observed departures, as a check.

## Using AWS S3

Log in once, then point the pipeline at the data file in your bucket:

```
aws configure
python check_cloud.py your-bucket-name
python run_pipeline.py s3://your-bucket-name/path/bronze_routes.parquet
python -m streamlit run app.py
```

`check_cloud.py` lists the files, so you can copy the right path. The bucket name is remembered in `cloud_settings.json`, and the dashboard then reads the gold tables straight from S3. If S3 cannot be reached, the dashboard shows the last copy on this computer and says so.

The pipeline writes its results under `flights/` in that bucket and replaces them on each run. No keys are stored in this repository. For another provider, change `cloud.py`.

The processing runs on the computer that runs the script. The cloud stores the files.

## Data

- Flights: Expedia "Flight Prices" (Kaggle, D. Wong, CC BY 4.0), one-way US flights searched 16 April to 5 October 2022. Not included here.
- Airport names: OurAirports (public domain).
- US holidays 2022: generated with the Python `holidays` library.

## Limitations

- US domestic flights, 2022 only, about 9 weeks before departure.
- The validation rules are my own assumptions.
- The S3 option has automated checks against a simulated S3.
- The ingestion does not run on a schedule. It runs when someone starts it.

## AI use

Code and documentation in this repository were drafted with an AI assistant. I am responsible for reviewing and testing them.

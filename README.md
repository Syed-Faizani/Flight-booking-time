# When is the cheapest time to book a flight?

This project shows **how the fare on a flight route changes as the departure date gets closer**, and from that, when it is cheapest to book.

Team portfolio project, Big Data and Business Intelligence, SRH University Leipzig.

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

## Using your own cloud

By default the "cloud" is a local folder called `cloud/`. To use AWS S3:

```
aws configure
$env:CLOUD_BUCKET = "your-bucket-name"
python run_pipeline.py data\itineraries.csv
```

(PowerShell. Files are written under `flights/` in the bucket and overwritten on each run.) For another provider, change `upload()` and `download()` in `cloud.py`. No keys are stored in this repository.

The processing runs on the computer that runs the script. The cloud stores the files. To process in the cloud, run the same script on a cloud server.

## Data

- Flights: Expedia "Flight Prices" (Kaggle, D. Wong, CC BY 4.0), one-way US flights searched 16 April to 5 October 2022. Not included here.
- Airport names: OurAirports (public domain).
- US holidays 2022: generated with the Python `holidays` library.

## Limitations

- US domestic flights, 2022 only, about 9 weeks before departure.
- The validation rules are our own assumptions.
- The S3 option was tested against a simulated S3, not a real AWS account.
- The ingestion does not run on a schedule. It runs when someone starts it.

## AI use

Code and documentation in this repository were drafted with an AI assistant. The team is responsible for reviewing and testing them.

"""Makes a small INVENTED flight file so anyone can run the project without the 31 GB data.

The fares are random numbers. They only show that the code works.
The file has the same column names as the Kaggle file, a few broken rows
(for quarantine) and one extra route (to show the route filter).
"""
import csv
import datetime
import math
import pathlib
import random

PATH = pathlib.Path(__file__).parent / "data" / "sample_flights.csv"
COLUMNS = ["legId", "searchDate", "flightDate", "startingAirport", "destinationAirport",
           "travelDuration", "isBasicEconomy", "isNonStop", "baseFare", "totalFare"]
ROUTES = {("ATL", "MIA"): (130, "PT2H0M"), ("MIA", "ATL"): (130, "PT2H5M"),
          ("JFK", "LAX"): (320, "PT6H20M"), ("LAX", "JFK"): (320, "PT5H35M"),
          ("ORD", "DEN"): (170, "PT2H45M"), ("DEN", "ORD"): (170, "PT2H30M"),
          ("BOS", "SFO"): (300, "PT6H40M")}


def main():
    random.seed(42)
    first, last = datetime.date(2022, 4, 16), datetime.date(2022, 10, 5)
    PATH.parent.mkdir(exist_ok=True)
    with open(PATH, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(COLUMNS)
        day = first + datetime.timedelta(days=1)
        number = 0
        while day <= last + datetime.timedelta(days=60):
            for (a, b), (usual, duration) in ROUTES.items():
                for _ in range(2):
                    number += 1
                    flight_price = usual * random.uniform(0.8, 1.25)
                    season = 1 + 0.15 * math.sin((day - first).days / 40)
                    nonstop = random.random() < 0.8
                    basic = random.random() < 0.2
                    for days_before in range(random.randint(1, 3), 61, 3):
                        search = day - datetime.timedelta(days=days_before)
                        if not first <= search <= last:
                            continue
                        curve = 1 + 0.25 * math.exp(-days_before / 6) + 0.002 * max(days_before - 25, 0)
                        total = round(flight_price * season * curve * random.uniform(0.95, 1.05), 2)
                        out.writerow([f"SAMPLE-{number}", search, day, a, b, duration,
                                      basic, nonstop, round(total / 1.15, 2), total])
            day += datetime.timedelta(days=1)
        # Broken rows on purpose
        out.writerow(["SAMPLE-bad1", "2022-06-01", "2022-06-20", "ATL", "MIA", "PT2H0M", False, True, 80, -5])
        out.writerow(["SAMPLE-bad2", "2022-06-01", "2022-06-20", "JFK", "LAX", "P2DT3H", False, True, 200, 260])
        out.writerow(["SAMPLE-bad3", "2022-07-10", "2022-07-01", "ORD", "DEN", "PT2H45M", False, True, 100, 130])
    return PATH


if __name__ == "__main__":
    print(main())

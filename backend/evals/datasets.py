"""Random data for the evals, from several fields, with the mess that real files have.

Status codes, abbreviations, empty cells, yes/no as Y/N, 1/0 or words, signed amounts: each data
set spells things its own way, because the AI never sees the values and has to cope with all of
them. The same seed gives the same data. Reference answers are SQL, so they hold for any seed.
"""

import random
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd

Tables = dict[str, pd.DataFrame]

FIRST_NAMES = (
    "Adam Alice Amir Bella Carlos Chloe Daniel Diana Elena Emil Farid Fiona George Greta Hana "
    "Hugo Ingrid Ivan Jana Jonas Karim Klara Leo Lucia Marek Maya Nina Noah Olga Oscar Petra "
    "Quentin Rosa Samir Sofia Tomas Uma Victor Wanda Yusuf Zoe"
).split()
LAST_NAMES = (
    "Adler Bauer Cerny Costa Dubois Eriksen Fischer Garcia Haas Horvat Ivanova Jensen Kovacs "
    "Kruger Lopez Mancini Moreau Nemec Novak Olsen Petrov Quinn Rossi Schmidt Silva Svoboda "
    "Tanaka Urban Vargas Weber Yilmaz Zeman"
).split()


def _weighted(rng: random.Random, options: dict[Any, float], count: int) -> list[Any]:
    return rng.choices(list(options), weights=list(options.values()), k=count)


def _uneven(rng: random.Random, options: Sequence[Any], count: int) -> list[Any]:
    """Some options are popular and some rare, so "which has the most" has one answer."""
    return rng.choices(options, weights=[rng.uniform(0.2, 1) for _ in options], k=count)


def _names(rng: random.Random, count: int) -> list[str]:
    pairs = [f"{first} {last}" for first in FIRST_NAMES for last in LAST_NAMES]
    return rng.sample(pairs, count)


def _days(rng: random.Random, start: str, end: str, count: int) -> list[date]:
    first = date.fromisoformat(start)
    span = (date.fromisoformat(end) - first).days
    return [first + timedelta(days=rng.randint(0, span)) for _ in range(count)]


def _moments(rng: random.Random, start: str, end: str, hours: range, count: int) -> list[datetime]:
    return [
        datetime(day.year, day.month, day.day, rng.choice(hours), rng.choice((0, 15, 30, 45)))
        for day in _days(rng, start, end, count)
    ]


def _money(rng: random.Random, low: float, high: float) -> float:
    return round(low + (high - low) * rng.betavariate(1.5, 4), 2)


def clinic(rng: random.Random) -> Tables:
    """F/M, Y/N, multi-word statuses, dates with a time, patients without insurance."""
    patients, doctors, visits = 220, 14, 2600
    specialties = ["Cardiology", "Dermatology", "General Practice", "Orthopedics", "Pediatrics"]
    status = _weighted(
        rng,
        {"completed": 70, "no-show": 12, "cancelled by patient": 11, "cancelled by clinic": 7},
        visits,
    )
    return {
        "patients": pd.DataFrame(
            {
                "Patient ID": range(1, patients + 1),
                "Full Name": _names(rng, patients),
                "Sex": _weighted(rng, {"F": 55, "M": 45}, patients),
                "Date of Birth": _days(rng, "1940-01-01", "2020-12-31", patients),
                "City": _uneven(rng, ["Vienna", "Graz", "Linz", "Salzburg", "Wels"], patients),
                "Insurance": _weighted(
                    rng, {"OEGK": 50, "SVS": 20, "Allianz": 12, None: 18}, patients
                ),
            }
        ),
        "doctors": pd.DataFrame(
            {
                "Doctor ID": range(1, doctors + 1),
                "Name": [f"Dr. {name}" for name in _names(rng, doctors)],
                "Specialty": [specialties[i % len(specialties)] for i in range(doctors)],
            }
        ),
        "visits": pd.DataFrame(
            {
                "Visit ID": range(1, visits + 1),
                "Patient ID": _uneven(rng, range(1, patients - 8), visits),
                "Doctor ID": _uneven(rng, range(1, doctors + 1), visits),
                "Starts At": _moments(rng, "2024-01-01", "2025-12-31", range(8, 18), visits),
                "Status": status,
                "Fee": [
                    _money(rng, 40, 300) if state in ("completed", "no-show") else None
                    for state in status
                ],
                "Paid": [
                    (
                        rng.choices("YN", weights=(8, 2))[0]
                        if state in ("completed", "no-show")
                        else None
                    )
                    for state in status
                ],
            }
        ),
    }


def company(rng: random.Random) -> Tables:
    """Short department names, ISO countries, an empty leaving date, a manager in the same table."""
    employees, absences = 260, 1900
    departments = {"R&D": 30, "Sales": 25, "Ops": 20, "HR": 7, "Finance": 8, "IT": 10}
    hired = _days(rng, "2015-01-01", "2025-06-30", employees)
    left = [
        (
            min(day + timedelta(days=rng.randint(120, 2200)), date(2025, 12, 20))
            if rng.random() < 0.22
            else None
        )
        for day in hired
    ]
    first_days = _days(rng, "2024-01-01", "2025-12-10", absences)
    return {
        "employees": pd.DataFrame(
            {
                "Emp No": range(1001, 1001 + employees),
                "First Name": rng.choices(FIRST_NAMES, k=employees),
                "Last Name": rng.choices(LAST_NAMES, k=employees),
                "Dept": _weighted(rng, departments, employees),
                "Level": _weighted(
                    rng, {"Junior": 35, "Mid": 35, "Senior": 22, "Lead": 8}, employees
                ),
                "Country": _weighted(rng, {"CZ": 45, "DE": 25, "PL": 18, "GB": 12}, employees),
                "Hired": hired,
                "Left": left,
                "Monthly Salary (EUR)": [rng.randrange(1800, 9000, 50) for _ in range(employees)],
                "Bonus": [
                    rng.randrange(200, 5000, 100) if rng.random() < 0.4 else None
                    for _ in range(employees)
                ],
                "Manager": [
                    None if i < 6 else 1001 + rng.randrange(0, min(i, 30)) for i in range(employees)
                ],
            }
        ),
        "absences": pd.DataFrame(
            {
                "Emp No": _uneven(rng, range(1001, 1001 + employees - 15), absences),
                "Type": _weighted(
                    rng, {"VACATION": 55, "SICK_LEAVE": 32, "PARENTAL": 4, "UNPAID": 9}, absences
                ),
                "First Day": first_days,
                "Days": [rng.choice((1, 1, 2, 3, 5, 5, 10, 14)) for _ in range(absences)],
                "Approved": _weighted(rng, {"Yes": 88, "No": 12}, absences),
            }
        ),
    }


def streaming(rng: random.Random) -> Tables:
    """Country names in short form, 1/0 flags, ratings most people don't leave, a many-to-one."""
    titles, users, views = 90, 400, 5000
    adjectives = "Silent Golden Broken Hidden Last Electric Frozen Distant Crimson Lonely".split()
    nouns = "River Empire Signal Garden Harbor Detective Orchestra Summer Machine".split()
    kinds = _weighted(rng, {"Movie": 60, "TV Show": 40}, titles)
    ended = [
        rng.choice(_days(rng, "2024-06-01", "2025-12-31", 1)) if rng.random() < 0.3 else None
        for _ in range(users)
    ]
    return {
        "titles": pd.DataFrame(
            {
                "Title ID": range(1, titles + 1),
                "Title": rng.sample([f"{a} {n}" for a in adjectives for n in nouns], titles),
                "Kind": kinds,
                "Genre": _uneven(
                    rng, ["Sci-Fi", "Comedy", "Drama", "Documentary", "Horror", "Kids"], titles
                ),
                "Release Year": [rng.randint(1995, 2025) for _ in range(titles)],
                "Runtime (min)": [
                    rng.randint(75, 190) if kind == "Movie" else None for kind in kinds
                ],
                "Original": [rng.choice((0, 0, 1)) for _ in range(titles)],
            }
        ),
        "users": pd.DataFrame(
            {
                "User ID": range(1, users + 1),
                "Country": _weighted(
                    rng, {"USA": 40, "UK": 20, "Germany": 15, "Brazil": 15, "Japan": 10}, users
                ),
                "Plan": _weighted(rng, {"free": 45, "basic": 30, "premium": 25}, users),
                "Joined": _days(rng, "2022-01-01", "2024-05-31", users),
                "Cancelled On": ended,
                "Age": [rng.randint(16, 75) if rng.random() < 0.85 else None for _ in range(users)],
            }
        ),
        "views": pd.DataFrame(
            {
                "View ID": range(1, views + 1),
                "User ID": _uneven(rng, range(1, users - 20), views),
                "Title ID": _uneven(rng, range(1, titles - 3), views),
                "Started At": _moments(rng, "2024-06-01", "2025-12-31", range(0, 24), views),
                "Minutes Watched": [rng.randint(1, 180) for _ in range(views)],
                "Device": _weighted(
                    rng, {"Smart TV": 40, "Android": 22, "iOS": 20, "Web": 18}, views
                ),
                "Rating": [
                    rng.randint(1, 5) if rng.random() < 0.25 else None for _ in range(views)
                ],
            }
        ),
    }


def logistics(rng: random.Random) -> Tables:
    """Upper-case codes, airport codes, an empty delivery date, one-to-many claims."""
    shipments, claims = 3200, 260
    carriers = {"DHL": 30, "UPS": 25, "FedEx": 20, "DPD": 15, "GLS": 10}
    hubs = ["PRG", "VIE", "FRA", "CDG", "WAW", "MAD"]
    shipped = _days(rng, "2024-01-01", "2025-12-15", shipments)
    status = _weighted(
        rng, {"DELIVERED": 82, "IN_TRANSIT": 8, "LOST": 3, "RETURNED_TO_SENDER": 7}, shipments
    )
    origins = _uneven(rng, hubs, shipments)
    claim_status = _weighted(rng, {"APPROVED": 45, "REJECTED": 30, "OPEN": 25}, claims)
    return {
        "shipments": pd.DataFrame(
            {
                "Tracking No": [f"T{100000 + i}" for i in range(shipments)],
                "Carrier": _weighted(rng, carriers, shipments),
                "Service": _weighted(rng, {"EXP": 25, "STD": 55, "ECO": 20}, shipments),
                "From": origins,
                "To": [rng.choice([hub for hub in hubs if hub != origin]) for origin in origins],
                "Weight (kg)": [_money(rng, 0.2, 60) for _ in range(shipments)],
                "Shipped": shipped,
                "Promised": [day + timedelta(days=rng.randint(2, 6)) for day in shipped],
                "Delivered": [
                    day + timedelta(days=rng.randint(1, 9)) if state == "DELIVERED" else None
                    for day, state in zip(shipped, status, strict=True)
                ],
                "Status": status,
                "Price": [_money(rng, 6, 180) for _ in range(shipments)],
                "Insured": _weighted(rng, {"TRUE": 30, "FALSE": 70}, shipments),
            }
        ),
        "claims": pd.DataFrame(
            {
                "Claim ID": range(1, claims + 1),
                "Tracking No": [f"T{100000 + i}" for i in rng.sample(range(shipments), claims - 40)]
                + [f"T{100000 + rng.randrange(shipments)}" for _ in range(40)],
                "Reason": _weighted(rng, {"damaged": 50, "late": 30, "missing items": 20}, claims),
                "Status": claim_status,
                "Refund": [
                    _money(rng, 10, 400) if state == "APPROVED" else None for state in claim_status
                ],
            }
        ),
    }


def real_estate(rng: random.Random) -> Tables:
    """Listing jargon, an empty sale date, a price that is monthly or total depending on the row."""
    listings, viewings = 700, 2800
    agents = _names(rng, 12)
    deal = _weighted(rng, {"sale": 60, "rent": 40}, listings)
    listed = _days(rng, "2024-01-01", "2025-11-30", listings)
    return {
        "listings": pd.DataFrame(
            {
                "Listing ID": range(1, listings + 1),
                "Type": _weighted(rng, {"apartment": 60, "house": 25, "studio": 15}, listings),
                "Deal": deal,
                "District": _uneven(
                    rng, ["Old Town", "Riverside", "North Hill", "Harbor", "West End"], listings
                ),
                "Bedrooms": [rng.randint(0, 5) for _ in range(listings)],
                "Area (m2)": [rng.randint(18, 240) for _ in range(listings)],
                "Price": [
                    (
                        rng.randrange(90_000, 900_000, 1000)
                        if kind == "sale"
                        else rng.randrange(400, 3500, 10)
                    )
                    for kind in deal
                ],
                "Listed": listed,
                "Closed": [
                    day + timedelta(days=rng.randint(5, 150)) if rng.random() < 0.6 else None
                    for day in listed
                ],
                "Energy Class": [
                    rng.choice("ABCDEFG") if rng.random() < 0.8 else None for _ in range(listings)
                ],
                "Balcony": [rng.choice(("yes", "no")) for _ in range(listings)],
                "Agent": _uneven(rng, agents, listings),
            }
        ),
        "viewings": pd.DataFrame(
            {
                "Listing ID": _uneven(rng, range(1, listings - 60), viewings),
                "Viewed At": _moments(rng, "2024-01-05", "2025-12-31", range(9, 19), viewings),
                "Outcome": _weighted(
                    rng, {"offer made": 12, "interested": 38, "not interested": 50}, viewings
                ),
            }
        ),
    }


def bank(rng: random.Random) -> Tables:
    """One flat export: spending is negative, merchants are free text, some rows uncategorized."""
    merchants = {
        "Groceries": ["LIDL 0412 PRAHA", "ALBERT HYPERMARKET", "TESCO EXPRESS 77"],
        "Transport": ["UBER *TRIP", "SHELL 2231", "CZECH RAILWAYS E-SHOP"],
        "Dining": ["STARBUCKS 118", "PIZZA NUOVA", "MCDONALDS 5530"],
        "Subscriptions": ["NETFLIX.COM", "SPOTIFY AB"],
        "Health": ["PHARMACY U ANDELA", "CITY GYM"],
    }
    rows = []
    for _ in range(3000):
        category = rng.choices(list(merchants), weights=(38, 22, 24, 8, 8))[0]
        rows.append(
            {
                "Description": rng.choice(merchants[category]),
                "Category": category if rng.random() < 0.9 else None,
                "Amount": -_money(rng, 2, 160),
            }
        )
    for _ in range(48):
        rows.append(
            {
                "Description": rng.choice(["ACME CORP PAYROLL", "REFUND AMAZON EU"]),
                "Category": "Income",
                "Amount": _money(rng, 300, 4200),
            }
        )
    rng.shuffle(rows)
    days = sorted(_days(rng, "2024-01-01", "2025-12-31", len(rows)))
    accounts = _weighted(rng, {"CHECKING": 60, "CREDIT": 30, "SAVINGS": 10}, len(rows))
    frame = pd.DataFrame(rows)
    frame.insert(0, "Booked", days)
    frame.insert(1, "Account", accounts)
    return {"transactions": frame}


DATASETS: dict[str, Callable[[random.Random], Tables]] = {
    "clinic": clinic,
    "company": company,
    "streaming": streaming,
    "logistics": logistics,
    "real_estate": real_estate,
    "bank": bank,
}


def make_csv_files(name: str, seed: int) -> dict[str, bytes]:
    """CSV files, so that the data goes through the same import as a user's upload."""
    tables = DATASETS[name](random.Random(f"{name}-{seed}"))
    return {
        f"{table}.csv": frame.convert_dtypes().to_csv(index=False).encode()
        for table, frame in tables.items()
    }

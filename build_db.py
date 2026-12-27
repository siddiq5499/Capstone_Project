import csv, sqlite3
from pathlib import Path
import pandas as pd


def insert(db, table, row):
    columns = ",".join(row)
    params = ",".join("?" for key in row)
    db.execute(f"INSERT INTO {table} ({columns}) VALUES ({params})", list(row.values()))


def run():
    db = sqlite3.connect("data/care.db")
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(Path("schema.sql").read_text())
    counts = []
    examples = {}
    for table in ["plans", "subscribers", "agents", "tickets", "monthly_usage"]:
        folder = Path("data") if table in ("plans", "agents") else Path("data/clean")
        with (folder / f"{table}.csv").open(encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                if table == "subscribers":
                    row = {
                        k: v
                        for k, v in row.items()
                        if not k.endswith("_imputed")
                        and k not in ("billing_mismatch", "signup_date_invalid")
                    }
                    row["autopay"] = int(row["autopay"] == "Yes")
                row = {k: v if v != "" else None for k, v in row.items()}
                examples.setdefault(table, row)
                insert(db, table, row)
        counts.append(
            (table, db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        )
    db.commit()
    pd.DataFrame(counts, columns=["table", "rows"]).to_csv(
        "outputs/db_counts.csv", index=False
    )
    first = examples["subscribers"]
    sample = dict(first, subscriber_id="S9999", phone="0000000000")
    defaults = sample.copy()
    defaults.pop("support_calls_30d")
    tests = dict(
        fk_unknown_plan=dict(sample, plan_id="P99"),
        pk_duplicate=dict(sample, subscriber_id="S0001"),
        unique_phone=dict(sample, phone=first["phone"]),
        not_null_name=dict(sample, name=None),
        fk_unknown_subscriber=dict(
            examples["tickets"], subscriber_id="S9999", ticket_id="T9999"
        ),
        defaults=defaults,
    )
    results = []
    for name, row in tests.items():
        try:
            insert(
                db, "tickets" if name == "fk_unknown_subscriber" else "subscribers", row
            )
            country, calls = db.execute(
                "SELECT country,support_calls_30d FROM subscribers WHERE subscriber_id='S9999'"
            ).fetchone()
            results.append(
                (name, False, f"country={country};support_calls_30d={calls}")
            )
        except sqlite3.IntegrityError as error:
            results.append((name, True, str(error)))
        finally:
            db.rollback()
    db.close()
    pd.DataFrame(results, columns=["test", "raised", "message"]).to_csv(
        "outputs/constraint_tests.csv", index=False
    )


if __name__ == "__main__":
    run()

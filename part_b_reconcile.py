# SQLite rounds halves away from zero, pandas to even. Allow one cent
# plus 1e-9 for floating point subtraction at the comparison boundary.
import re, sqlite3, shutil
from pathlib import Path
from time import perf_counter
import duckdb
import pandas as pd
import numpy as np

out = Path("outputs")
db = sqlite3.connect("data/care.db")
db.execute("PRAGMA foreign_keys = ON")
queries = {}
for section in Path("queries.sql").read_text().split("-- name: ")[1:]:
    name, sql = section.split("\n", 1)
    queries[name[:3]] = sql.strip()
shutil.copyfile(out / "sql_q09_features.csv", out / "subscriber_features.csv")
unpaged = queries["q01"].split("LIMIT")[0]
(out / "q01_unpaged_rows.txt").write_text(
    str(len(pd.read_sql_query(unpaged, db))) + "\n"
)
subscribers = pd.read_csv("data/clean/subscribers.csv")
plans = pd.read_csv("data/plans.csv")
tickets = pd.read_csv("data/clean/tickets.csv")
monthly_usage = pd.read_csv("data/clean/monthly_usage.csv")
charge = "monthly_charges_inr"
sid = "subscriber_id"


def top():
    d = subscribers[["city", sid, charge]].sort_values(
        ["city", charge, sid], ascending=[True, False, True]
    )
    group = d.groupby("city")
    d["row_num"] = group.cumcount() + 1
    d["rnk"] = group[charge].rank(method="min", ascending=False)
    d["dense_rnk"] = group[charge].rank(method="dense", ascending=False)
    d["city_avg_charges_inr"] = group[charge].transform("mean")
    return d[d.row_num <= 3].reset_index(drop=True)


def trend():
    d = monthly_usage.sort_values([sid, "month"])
    g = d.groupby(sid).data_gb
    d["usage_oct_gb"] = d.data_gb
    d["usage_sep_gb"] = g.shift()
    d["usage_change_pct"] = (100 * (d.data_gb - d.usage_sep_gb) / d.usage_sep_gb).round(
        2
    )
    d["usage_3m_avg_gb"] = g.rolling(3).mean().droplevel(0).round(2)
    return (
        d[d.month == "2026-10"]
        .drop(columns=["month", "data_gb"])
        .reset_index(drop=True)
    )


def matches(a, b):
    if a.shape != b.shape or list(a) != list(b):
        return False
    for k in a:
        if pd.api.types.is_numeric_dtype(a[k]):
            if not np.isclose(
                a[k], b[k], atol=0.01 + 1e-9, rtol=0, equal_nan=True
            ).all():
                return False
        elif a[k].tolist() != b[k].tolist():
            return False
    return True


summary = subscribers.groupby("plan_id", as_index=False).agg(
    subscribers=(sid, "size"),
    avg_charges_inr=(charge, "mean"),
    churn_rate_pct=("churned", "mean"),
)
summary.churn_rate_pct *= 100
all_plans = (
    plans[["plan_id", "plan_name"]]
    .merge(summary[["plan_id", "subscribers"]], how="left", on="plan_id")
    .fillna(0)
)
b, r = [set(tickets.loc[tickets.category == cat, sid]) for cat in ("billing", "router")]
sets = pd.DataFrame(
    [
        dict(
            n_union_all=len(b) + len(r),
            n_union=len(b | r),
            n_intersect=len(b & r),
            n_billing_only=len(b - r),
        )
    ]
)
results = []
times = []


def compare(q, engine, other):
    reference = pd.read_csv(next(out.glob("sql_" + q + "_*.csv")))
    results.append((q, engine, len(reference), len(other), matches(reference, other)))


for q, frame in zip(["q02", "q03", "q05"], [summary, all_plans, sets]):
    compare(q, "pandas", frame)
for q, fn in [("q07", top), ("q08", trend)]:
    for engine, run in [
        ("sqlite", lambda: pd.read_sql_query(queries[q], db)),
        ("pandas", fn),
        ("duckdb", lambda: duckdb.sql(queries[q]).df()),
    ]:
        start = perf_counter()
        frame = run()
        times.append((engine, q, perf_counter() - start))
        if engine == "pandas" or (engine == "duckdb" and q == "q07"):
            compare(q, engine, frame)
db.close()
pd.DataFrame(results, columns="query engine rows_sql rows_other match".split()).to_csv(
    out / "sql_pandas_reconciliation.csv", index=False
)
pd.DataFrame(times, columns="engine query seconds".split()).to_csv(
    out / "engine_comparison.csv", index=False
)

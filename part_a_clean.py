import pandas as pd
import os 
from collections import Counter
from schema_check import SCHEMA, validate_record
df = pd.read_csv(
    "data/raw_subscribers.csv",
    dtype=str,
    keep_default_na=False
)

audit = {}

audit["rows"] = len(df)

audit["exact_duplicate_rows"] = df.duplicated().sum()

audit["key_duplicate_rows_after_exact"] = (
    df.drop_duplicates().duplicated("subscriber_id").sum()
)
missing_values = ["", "NA", "null", "None"]

audit["missing_tenure_months"] = (
    df["tenure_months"].str.strip().isin(missing_values).sum()
)

audit["missing_monthly_charges_inr"] = (
    df["monthly_charges_inr"].str.strip().isin(missing_values).sum()
)

audit["missing_support_calls_30d"] = (
    df["support_calls_30d"].str.strip().isin(missing_values).sum()
)

audit["missing_plan_id"] = (
    df["plan_id"].str.strip().isin(missing_values).sum()
)
audit["contract_distinct_raw"] = df["contract"].nunique()

audit["city_distinct_raw"] = df["city"].nunique()
tenure = pd.to_numeric(df["tenure_months"], errors="coerce")

charges = pd.to_numeric(df["monthly_charges_inr"], errors="coerce")

total_billed = pd.to_numeric(df["total_billed_inr"], errors="coerce")

audit["tenure_out_of_range"] = (
    (tenure < 1) | (tenure > 72)
).sum()

audit["monthly_charges_not_positive"] = (charges <= 0).sum()
valid_rows = tenure.between(1, 72) & (charges > 0)

audit["billing_total_mismatch"] = (
    valid_rows & (total_billed != tenure * charges)
).sum()
signup_dates = pd.to_datetime(
    df["signup_date"], errors="coerce"
)

audit["unparseable_signup_date"] = signup_dates.isna().sum()
plans = pd.read_csv("data/plans.csv")

plan_ids = df["plan_id"].str.strip()

audit["unknown_plan_id"] = (
    ~plan_ids.isin(missing_values)
    & ~plan_ids.isin(plans["plan_id"])
).sum()
audit_report = pd.DataFrame(
    audit.items(),
    columns=["check", "value"]
)

audit_report.to_csv("outputs/audit_report.csv", index=False, lineterminator="\n")

print(audit_report)

def validation_summary(data, stage):
    counts = Counter()
    invalid_rows = 0

    for record in data.to_dict("records"):
        violations = validate_record(record, SCHEMA)

        if violations:
            invalid_rows += 1

        counts.update(violations)

    report = []

    for (field, rule), count in sorted(counts.items()):
        report.append([stage, field, rule, count])

    report.append([
        stage,
        "ALL",
        "rows_with_any_violation",
        invalid_rows
    ])

    return report
raw_validation = validation_summary(df, "raw")

validation_report = pd.DataFrame(
    raw_validation,
    columns=["stage", "field", "rule", "violations"]
)

print(validation_report)
def clean_subscribers(raw):
    clean = raw.copy()

    for column in clean.columns:
        clean[column] = clean[column].str.strip().str.replace(
            r"\s+", " ", regex=True
        )
    for column in clean.columns:
        if column != "cancellation_reason":
            clean[column] = clean[column].replace(
                missing_values, pd.NA
            )
    clean["name"] = clean["name"].str.title()

    clean["phone"] = (
        clean["phone"]
        .str.replace(r"\D", "", regex=True)
        .str[-10:]
    )

    clean["contract"] = (
        clean["contract"]
        .str.lower()
        .str.replace(" ", "-")
        .replace("mnth-to-month", "month-to-month")
    )

    clean["city"] = clean["city"].str.title()
    clean = clean.drop_duplicates(keep="first")

    clean = clean.sort_values(
        "last_updated",
        kind="stable"
    )

    clean = clean.drop_duplicates(
        subset="subscriber_id",
        keep="last"
    )
    invalid_plan = ~clean["plan_id"].isin(plans["plan_id"])

    rejected = clean[invalid_plan].copy()

    rejected["entity"] = "subscriber"
    rejected["record_id"] = rejected["subscriber_id"]
    rejected["reason"] = "unknown_plan_id"

    rejected.loc[
        rejected["plan_id"].isna(), "reason"
    ] = "missing_plan_id"

    rejected = rejected[["entity", "record_id", "reason"]]

    clean = clean[~invalid_plan].copy()
    numeric_columns = [
        "tenure_months",
        "monthly_charges_inr",
        "total_billed_inr",
        "support_calls_30d",
        "retention_offer_declined",
        "churned"
    ]

    for column in numeric_columns:
        clean[column] = pd.to_numeric(
            clean[column], errors="coerce"
        )

    clean.loc[
        ~clean["tenure_months"].between(1, 72),
        "tenure_months"
    ] = pd.NA

    clean.loc[
        clean["monthly_charges_inr"] <= 0,
        "monthly_charges_inr"
    ] = pd.NA
    impute_columns = [
        "tenure_months",
        "monthly_charges_inr",
        "support_calls_30d"
    ]

    for column in impute_columns:
        clean[column + "_imputed"] = clean[column].isna()

    clean["tenure_months"] = clean["tenure_months"].fillna(
        clean["tenure_months"].median()
    )

    clean["support_calls_30d"] = clean["support_calls_30d"].fillna(
        clean["support_calls_30d"].median()
    )

    plan_median = clean.groupby("plan_id")[
        "monthly_charges_inr"
    ].transform("median")

    clean["monthly_charges_inr"] = clean["monthly_charges_inr"].fillna(
        plan_median
    )

    clean["tenure_months"] = clean["tenure_months"].astype(int)

    clean["support_calls_30d"] = clean["support_calls_30d"].astype(int)
    dates = pd.to_datetime(
        clean["signup_date"], errors="coerce"
    )

    clean["signup_date"] = dates.dt.strftime("%Y-%m-%d").fillna("")
    clean["billing_mismatch"] = (
        ~clean["tenure_months_imputed"]
        & ~clean["monthly_charges_inr_imputed"]
        & (
            clean["total_billed_inr"]
            != clean["tenure_months"] * clean["monthly_charges_inr"]
        )
    )

    clean["signup_date_invalid"] = dates.isna()
    clean["retention_offer_declined"] = (
        clean["retention_offer_declined"].astype(int)
    )

    clean["churned"] = clean["churned"].astype(int)

    clean = clean.drop(
        columns=["total_billed_inr", "last_updated"]
    )

    clean = clean.sort_values("subscriber_id")

    clean = clean.reset_index(drop=True)


    return clean, rejected
import hashlib
import json
import random
from pathlib import Path
from part_a_ingest import fetch_all, MockTicketAPI

out = Path("outputs")
folder = Path("data/clean")
folder.mkdir(parents=True, exist_ok=True)
def clean_all():
    subs, rejected = clean_subscribers(df)
    ids = subs["subscriber_id"]

    path = folder / "subscribers.csv"
    subs.to_csv(path, index=False, lineterminator="\n")

    rows, _ = fetch_all(MockTicketAPI(), sleep=lambda s: None)

    tickets = pd.DataFrame(rows)
    usage = pd.read_csv("data/monthly_usage.csv")

    rejects = [rejected]

    for entity, table, key in [
        ("ticket", tickets, tickets["ticket_id"]),
        ("monthly_usage", usage, usage["subscriber_id"] + "|" + usage["month"])
    ]:
        orphan = ~table["subscriber_id"].isin(ids)

        rejects.append(pd.DataFrame({
            "entity": entity,
            "record_id": key[orphan],
            "reason": "orphan_subscriber"
        }))

    tickets = tickets[
        tickets["subscriber_id"].isin(ids)
    ].sort_values("ticket_id")

    tickets["created_at"] = pd.to_datetime(tickets["created_at"])

    tickets.to_csv(
        folder / "tickets.csv",
        index=False, lineterminator="\n",
        date_format="%Y-%m-%dT%H:%M:%S"
    )

    usage = usage[usage["subscriber_id"].isin(ids)]

    usage.to_csv(folder / "monthly_usage.csv", index=False, lineterminator="\n")

    pd.concat(rejects, ignore_index=True).to_csv(
        out / "rejected_rows.csv", index=False, lineterminator="\n"
    )
    log = {
        "exact_duplicates_dropped": int(audit["exact_duplicate_rows"]),
        "stale_key_duplicates_dropped": int(audit["key_duplicate_rows_after_exact"]),
        "rejected_subscribers": len(rejected),
        "imputed_tenure_months": int(subs["tenure_months_imputed"].sum()),
        "imputed_monthly_charges_inr": int(subs["monthly_charges_inr_imputed"].sum()),
        "imputed_support_calls_30d": int(subs["support_calls_30d_imputed"].sum()),
        "billing_mismatch_flagged": int(subs["billing_mismatch"].sum()),
        "signup_date_invalid_flagged": int(subs["signup_date_invalid"].sum()),
        "subscribers_out": len(subs),
        "tickets_out": len(tickets),
        "usage_rows_out": len(usage),
        "rejected_tickets": len(rejects[1]),
        "rejected_usage_rows": len(rejects[2])
    }

    return subs, log, hashlib.sha256(path.read_bytes()).hexdigest()
_, _, first = clean_all()

clean_df, log, second = clean_all()

log.update(sha256_run1=first, sha256_run2=second)

(out / "clean_log.json").write_text(
    json.dumps(log, indent=4)
)

assert first == second
clean_validation = validation_summary(
    clean_df.astype(str), "clean"
)

pd.DataFrame(
    raw_validation + clean_validation,
    columns=["stage", "field", "rule", "violations"]
).to_csv(out / "validation_report.csv", index=False, lineterminator="\n")
charge = "monthly_charges_inr"

known = clean_df[
    ~clean_df["monthly_charges_inr_imputed"]
].reset_index(drop=True)

hidden = random.Random(7).sample(range(len(known)), 200)

train = known.drop(hidden)
test = known.loc[hidden]

estimates = {
    "global_mean": train[charge].mean(),
    "global_median": train[charge].median(),
    "plan_median": test["plan_id"].map(
        train.groupby("plan_id")[charge].median()
    )
}

errors = []

for strategy, estimate in estimates.items():
    mae = (test[charge] - estimate).abs().mean()
    errors.append([strategy, mae])

experiment = pd.DataFrame(
    errors,
    columns=["strategy", "mae_inr"]
)

experiment.to_csv(
    out / "imputation_experiment.csv",
    index=False, lineterminator="\n"
)

print(log)
print(experiment)
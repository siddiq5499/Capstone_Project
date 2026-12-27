import json
from pathlib import Path
import pandas as pd

out = Path("outputs")
tickets = pd.read_csv("data/clean/tickets.csv")
scores = pd.read_csv(out / "churn_scores.csv")
results = pd.read_csv(out / "extraction_results.csv")
accepted = results[results.status == "accepted"]
data = accepted.merge(
    tickets[["ticket_id", "subscriber_id", "created_at"]],
    on="ticket_id",
    validate="one_to_one",
).merge(scores, on="subscriber_id", validate="many_to_one")
data["urgency_order"] = data.urgency.map({"urgent": 0, "normal": 1, "low": 2})
data["risk_order"] = data.risk_band.map({"High": 0, "Medium": 1, "Low": 2})
simple = data.sort_values(["urgency_order", "created_at", "ticket_id"]).head(25)
risk = data.sort_values(
    ["urgency_order", "risk_order", "created_at", "ticket_id"]
).head(25)
risk.to_csv(
    out / "priority_queue.csv",
    columns="ticket_id subscriber_id urgency issue_type risk_band churn_probability".split(),
    index=False,
)

# Only look up outcomes after both queues are fixed.
labels = pd.read_csv(out / "subscriber_features.csv").set_index("subscriber_id").churned
report = {"base_churn_rate": float(labels.mean())}
for name, queue in [("urgency_only", simple), ("risk_aware", risk)]:
    ids = queue.subscriber_id.unique()
    report[name + "_distinct_subscribers"] = len(ids)
    report[name + "_churn_rate"] = float(labels.loc[ids].mean())
report["risk_aware_lift"] = report["risk_aware_churn_rate"] / report["base_churn_rate"]
report["urgency_only_low_band_tickets"] = int((simple.risk_band == "Low").sum())
(out / "queue_evaluation.json").write_text(json.dumps(report, indent=2))

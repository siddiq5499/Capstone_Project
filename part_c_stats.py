from pathlib import Path
import json
import pandas as pd
import numpy as np
from scipy import stats

out = Path("outputs")
df = pd.read_csv("data/clean/tickets.csv").dropna(subset=["resolution_hours"])
agents = pd.read_csv("data/agents.csv")
hours = df.resolution_hours
values = hours.to_numpy()


def write(name, columns, rows):
    pd.DataFrame(rows, columns=columns.split()).to_csv(
        out / (name + ".csv"), index=False
    )


# Use the same feature rows and Pearson correlation as the heatmap.
features = pd.read_csv(out / "subscriber_features.csv")
correlation = features["usage_change_pct"].corr(features["churned"])
(out / "chart_numbers.json").write_text(
    json.dumps({"usage_change_pct_churned_correlation": float(correlation)},
               indent=2, allow_nan=False),
    encoding="utf-8",
)

q1, q3 = hours.quantile([0.25, 0.75])
pop_sd = values.std()
metrics = dict(
    n=len(df),
    mean=hours.mean(),
    median=hours.median(),
    std_sample=hours.std(),
    std_population=pop_sd,
    skew=hours.skew(),
    q1=q1,
    q3=q3,
)
write("descriptives", "metric value", metrics.items())
flags = [("IQR", k, (hours > q3 + k * (q3 - q1)).sum()) for k in (1.0, 1.5, 3.0)]
flags.append(("z-score", 3, (abs((values - values.mean()) / pop_sd) > 3).sum()))
write("outliers", "method parameter count", flags)

samples = dict(
    srs=df.sample(400, random_state=7),
    stratified=df.groupby("city", group_keys=False).sample(
        frac=400 / len(df), random_state=7
    ),
    convenience=df.sort_values(["city", "ticket_id"]).head(400),
)
shares = df.city.value_counts(normalize=True)
results = []
for method, sample in samples.items():
    tvd = (
        shares.sub(sample.city.value_counts(normalize=True), fill_value=0).abs().sum()
        / 2
    )
    results.append(
        (method, len(sample), abs(sample.resolution_hours.mean() - hours.mean()), tvd)
    )
write("sampling", "method n mean_error city_tvd", results)
rng = np.random.default_rng(42)
means = pd.Series(
    [rng.choice(values, size=50, replace=True).mean() for _ in range(500)]
)
se = pop_sd / np.sqrt(50)
clt = dict(
    empirical_sd_of_means=means.std(),
    theoretical_se=se,
    ratio=means.std() / se,
    skew_of_means=means.skew(),
    skew_of_population=hours.skew(),
)
(out / "clt.json").write_text(json.dumps(clt, indent=2))

tests = []


def record(description, stat, dof, p=None):
    if p is None:
        p = 2 * stats.t.sf(abs(stat), dof)
    tests.append(
        (
            f"T{len(tests)+1}",
            description,
            stat,
            dof,
            p,
            "reject_H0" if p < 0.05 else "fail_to_reject_H0",
        )
    )


def one_sample(x, mu):
    return (np.mean(x) - mu) / (np.std(x, ddof=1) / np.sqrt(len(x)))


record("Mean resolution vs 24 hours", one_sample(values, 24), len(values) - 1)
weekday = pd.to_datetime(df.created_at).dt.day_of_week < 5
a, b = values[weekday], values[~weekday]
# The brief specifies Welch standard error with pooled degrees of freedom.
record(
    "Weekdays vs weekends",
    (a.mean() - b.mean()) / np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)),
    len(a) + len(b) - 2,
)
difference = (agents.hours_before - agents.hours_after).to_numpy()
record(
    "Paired agent hours before minus after",
    one_sample(difference, 0),
    len(difference) - 1,
)
metro = df[df.city.isin(["Bengaluru", "Delhi", "Hyderabad", "Mumbai"])]
groups = metro.groupby("city").resolution_hours
f, p = stats.f_oneway(*(x for city, x in groups))
record("Mean hours across metros", f, groups.ngroups - 1, p)
chi, p, dof, _ = stats.chi2_contingency(pd.crosstab(metro.city, metro.channel))
record("City and service channel independence", chi, dof, p)
write("hypothesis_tests", "test_id description statistic df p_value decision", tests)
intervals = []
for city, x in groups:
    margin = stats.t.ppf(0.975, len(x) - 1) * x.std() / np.sqrt(len(x))
    intervals.append((city, len(x), x.mean(), x.mean() - margin, x.mean() + margin))
write("confidence_intervals", "city n mean ci_low ci_high", intervals)

rates = []
for mu, n in [(24, 40), (28, 40), (24, 160), (28, 160)]:
    rng = np.random.default_rng(11)
    studies = rng.choice(values - values.mean() + mu, size=(2000, n), replace=True)
    t = (studies.mean(axis=1) - 24) / (studies.std(axis=1, ddof=1) / np.sqrt(n))
    rates.append((mu, n, (abs(t) > stats.t.ppf(0.975, n - 1)).mean()))
write("error_rates", "true_mean sample_size rejection_rate", rates)

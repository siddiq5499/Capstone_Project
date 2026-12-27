import json
from pathlib import Path
import pandas as pd
import numpy as np
from sklearn.model_selection import (
    train_test_split,
    StratifiedKFold,
    cross_validate,
    cross_val_predict,
)
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.metrics import (
    roc_auc_score,
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
)
from imblearn.over_sampling import SMOTE
from threadpoolctl import threadpool_limits

out = Path("outputs")


def save(name, data):
    (out / (name + ".json")).write_text(json.dumps(data, indent=2))


def table(name, columns, rows):
    df = pd.DataFrame(rows, columns=columns.split())
    df.to_csv(out / (name + ".csv"), index=False)
    return df


def lr(weight=None):
    return LogisticRegression(random_state=42, max_iter=1000, class_weight=weight)


def pipeline(model):
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), model)


df = pd.read_csv(out / "subscriber_features.csv")
numeric = "tenure_months monthly_charges_inr support_calls_30d autopay tickets_90d avg_resolution_hours high_priority_tickets usage_change_pct usage_3m_avg_gb".split()
for k in ["tickets_90d", "high_priority_tickets"]:
    df[k] = df[k].fillna(0)
categories = ["line", "contract"]
X = pd.get_dummies(
    df[numeric + categories], columns=categories, drop_first=True
).astype(float)
y = df.churned
train, test, a, b = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
cv = StratifiedKFold(5, shuffle=True, random_state=42)
lazy = np.zeros(len(b))
baseline = dict(
    train_rows=len(a),
    test_rows=len(b),
    train_churners=int(a.sum()),
    test_churners=int(b.sum()),
    lazy_accuracy=accuracy_score(b, lazy),
    lazy_recall=recall_score(b, lazy),
)


def leakage():
    extra = df[["retention_offer_declined", "cancellation_reason"]].copy()
    extra["cancellation_reason"] = extra.cancellation_reason.notna().astype(int)
    scan = []
    for name, col in df[numeric].join(extra).items():
        auc = roc_auc_score(y, col.fillna(col.median()))
        score = max(auc, 1 - auc)
        scan.append((name, score, score >= 0.90))
    table("leakage_scan", "feature single_feature_auc flagged", scan)
    comparison = []
    for name, data in [("clean", X), ("with_leaks", X.join(extra))]:
        fit = pipeline(lr()).fit(data.loc[a.index], a)
        prob = fit.predict_proba(data.loc[b.index])[:, 1]
        sizes = np.sort(abs(fit[-1].coef_[0]))
        comparison.append(
            (name, roc_auc_score(b, prob), sizes[-1], np.median(sizes[:-1]))
        )
    table(
        "leakage_model_comparison",
        "variant test_auc largest_abs_coefficient median_abs_other_coefficients",
        comparison,
    )


def compare_models():
    models = {"lr": lr()}
    for k in [3, 5, 7, 9, 11]:
        models[f"knn_k{k}"] = KNeighborsClassifier(n_neighbors=k, p=2)
    models["knn_k7_manhattan"] = KNeighborsClassifier(n_neighbors=7, p=1)
    for criterion in ["entropy", "gini"]:
        models["dt_" + criterion] = DecisionTreeClassifier(
            criterion=criterion, random_state=42
        )
    models["dt_entropy_d4"] = DecisionTreeClassifier(
        criterion="entropy", max_depth=4, random_state=42
    )
    for trees in [10, 20, 50, 100]:
        models[f"rf_{trees}"] = RandomForestClassifier(
            n_estimators=trees, random_state=42
        )
    for rate in [0.1, 0.5]:
        models[f"gb_lr{rate}"] = GradientBoostingClassifier(
            learning_rate=rate, max_depth=3, n_estimators=100, random_state=42
        )
    rows = []
    for name, model in models.items():
        result = cross_validate(
            pipeline(model),
            train,
            a,
            cv=cv,
            scoring=["f1", "roc_auc", "accuracy"],
            return_train_score=True,
            error_score="raise",
        )
        f = result["test_f1"]
        auc = result["test_roc_auc"]
        mean, sd = auc.mean(), auc.std(ddof=1)
        rows.append(
            (
                name,
                f.mean(),
                f.std(ddof=1),
                mean,
                sd,
                mean - 2 * sd,
                mean + 2 * sd,
                result["test_accuracy"].mean(),
                result["train_accuracy"].mean(),
                result["fit_time"].mean(),
            )
        )
    table(
        "model_comparison",
        "model cv_f1_mean cv_f1_std cv_auc_mean cv_auc_std cv_auc_low cv_auc_high cv_accuracy_mean train_accuracy_mean fit_seconds_mean",
        rows,
    )


def imbalance(plain):
    transform = plain[:-1]
    expanded, labels = SMOTE(random_state=42).fit_resample(
        transform.transform(train), a
    )
    baseline.update(
        smote_train_rows=len(labels), smote_train_churners=int(labels.sum())
    )
    save("split_and_baseline", baseline)
    rows = []
    for name, model, data in [
        ("none", plain, test),
        ("class_weight_balanced", pipeline(lr("balanced")).fit(train, a), test),
        ("smote", lr().fit(expanded, labels), transform.transform(test)),
    ]:
        prob = model.predict_proba(data)[:, 1]
        pred = prob >= 0.5
        rows.append(
            (
                name,
                accuracy_score(b, pred),
                precision_score(b, pred),
                recall_score(b, pred),
                f1_score(b, pred),
                roc_auc_score(b, prob),
            )
        )
    table("imbalance_comparison", "strategy accuracy precision recall f1 roc_auc", rows)


def choose(prob):
    rows = []
    for n in range(10, 71, 5):
        t = n / 100
        pred = prob >= t
        tn, fp, fn, tp = confusion_matrix(b, pred).ravel()
        value = tp * 0.35 * 4800 - (tp + fp) * 500
        rows.append(
            (
                t,
                tp,
                fp,
                fn,
                precision_score(b, pred),
                recall_score(b, pred),
                f1_score(b, pred),
                round(value),
            )
        )
    grid = table(
        "threshold_table", "threshold tp fp fn precision recall f1 net_value_inr", rows
    )
    # Keep the same predictions and charge an additional INR 500 per call.
    doubled = grid[["threshold", "net_value_inr"]].copy()
    doubled["net_value_inr"] -= (1000 - 500) * (grid["tp"] + grid["fp"])
    doubled.to_csv(out / "threshold_table_cost1000.csv", index=False, lineterminator="\n")

    best = grid.loc[grid.net_value_inr.idxmax()]
    f = grid.loc[grid.f1.idxmax()]
    save(
        "chosen_threshold",
        dict(
            threshold=best.threshold,
            net_value_inr=int(best.net_value_inr),
            f1_optimal_threshold=f.threshold,
            net_value_at_f1_optimal_inr=int(f.net_value_inr),
        ),
    )
    return best.threshold


def score_all(t):
    probs = cross_val_predict(pipeline(lr()), X, y, cv=cv, method="predict_proba")[:, 1]
    scores = pd.DataFrame(
        dict(
            subscriber_id=df.subscriber_id,
            churn_probability=probs.round(4),
            risk_band=np.select(
                [probs >= t, probs >= t / 2], ["High", "Medium"], default="Low"
            ),
        )
    )
    scores.to_csv(out / "churn_scores.csv", index=False, float_format="%.4f")
    groups = y.groupby(scores.risk_band)
    save(
        "churn_scores_summary",
        dict(
            oof_roc_auc=roc_auc_score(y, probs),
            threshold=t,
            rows_per_band=groups.size().to_dict(),
            churn_rate_per_band=groups.mean().to_dict(),
        ),
    )


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        leakage()
        compare_models()
        plain = pipeline(lr()).fit(train, a)
        imbalance(plain)
        threshold = choose(plain.predict_proba(test)[:, 1])
        table(
            "lr_coefficients", "feature coefficient", zip(X.columns, plain[-1].coef_[0])
        )
        score_all(threshold)

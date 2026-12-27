"""Derive README comparisons from the pipeline's reports. Run after Part E."""

import json
from pathlib import Path

import pandas as pd

OUT = Path("outputs")


def csv_report(name):
    return pd.read_csv(OUT / f"{name}.csv")


def json_report(name):
    return json.loads((OUT / f"{name}.json").read_text(encoding="utf-8"))


def main():
    values = {}
    ingest = json_report("ingest_report")
    values["a_duplicate_tickets"] = (
        ingest["raw_rows_fetched"] - ingest["unique_tickets"]
    )
    validation = csv_report("validation_report")
    invalid = validation[validation.field == "ALL"].set_index("stage").violations
    values["a_drop_in_rows_with_violations"] = invalid.raw - invalid.clean
    mae = csv_report("imputation_experiment").set_index("strategy").mae_inr
    for strategy in ("global_mean", "global_median"):
        values[f"a2_saving_vs_{strategy}_inr"] = mae[strategy] - mae.plan_median

    sets = csv_report("sql_q05_set_operations").iloc[0]
    values["b1_membership_overlap"] = sets.n_union_all - sets.n_union
    times = csv_report("engine_comparison").pivot(
        index="query", columns="engine", values="seconds"
    )
    for query, row in times.iterrows():
        values[f"b1_{query}_slowest_minus_fastest_seconds"] = row.max() - row.min()

    stats = csv_report("descriptives").set_index("metric").value
    counts = csv_report("db_counts").set_index("table").rows
    values["c_open_tickets"] = counts["tickets"] - stats["n"]
    values["c_mean_minus_median_hours"] = stats["mean"] - stats["median"]
    rates = csv_report("error_rates").pivot(
        index="true_mean", columns="sample_size", values="rejection_rate"
    )
    values["c1_mean_above_target_hours"] = stats["mean"] - rates.index.min()
    values["c2_extra_reviews"] = rates.columns.max() - rates.columns.min()
    values["c2_delay_hours"] = rates.index.max() - rates.index.min()
    values["c2_power_gain_pp"] = 100 * (rates.loc[28, 160] - rates.loc[28, 40])
    values["c2_type_i_drop_pp"] = 100 * (rates.loc[24, 40] - rates.loc[24, 160])
    flags = (
        csv_report("outliers").query("method == 'IQR'").set_index("parameter")["count"]
    )
    values["c4_iqr_hours"] = stats.q3 - stats.q1
    values["c4_cutoff_hours"] = stats.q3 + 1.5 * values["c4_iqr_hours"]
    values["c4_extra_reviews_loose"] = flags[1.0] - flags[1.5]
    values["c4_skipped_strict"] = flags[1.5] - flags[3.0]

    leak = csv_report("leakage_model_comparison").set_index("variant").test_auc
    values["d1_auc_increase_with_leaks"] = leak.with_leaks - leak.clean
    models = csv_report("model_comparison").set_index("model")
    for model in ("lr", "rf_100", "gb_lr0.1"):
        row = models.loc[model]
        values[f"d2_{model}_accuracy_gap_pp"] = 100 * (
            row.train_accuracy_mean - row.cv_accuracy_mean
        )
        if model != "lr":
            values[f"d2_lr_auc_lead_over_{model}"] = (
                models.loc["lr", "cv_auc_mean"] - row.cv_auc_mean
            )
            values[f"d2_{model}_fit_ratio_to_lr"] = (
                row.fit_seconds_mean / models.loc["lr", "fit_seconds_mean"]
            )
    imbalance = csv_report("imbalance_comparison").set_index("strategy")
    for metric in ("accuracy", "precision", "recall"):
        values[f"d3_weighted_minus_plain_{metric}_pp"] = 100 * (
            imbalance.loc["class_weight_balanced", metric]
            - imbalance.loc["none", metric]
        )

    chosen = json_report("chosen_threshold")
    grid = csv_report("threshold_table").set_index("threshold")
    doubled = csv_report("threshold_table_cost1000").set_index("threshold")
    best = grid.loc[chosen["threshold"]]
    f1 = grid.loc[chosen["f1_optimal_threshold"]]
    values["d4_calls_at_net_optimum"] = best.tp + best.fp
    values["d4_calls_saved"] = f1.tp + f1.fp - best.tp - best.fp
    values["d4_extra_churners_missed"] = best.fn - f1.fn
    values["d4_loss_at_f1_inr"] = best.net_value_inr - f1.net_value_inr
    values["d4_value_per_true_positive_inr"] = (
        best.net_value_inr + 500 * (best.tp + best.fp)
    ) / best.tp
    values["d4_cost1000_at_original_threshold_inr"] = doubled.loc[
        best.name, "net_value_inr"
    ]
    values["d4_cost1000_optimum"] = doubled.net_value_inr.idxmax()
    values["d4_cost1000_best_net_inr"] = doubled.net_value_inr.max()

    extraction = csv_report("extraction_tradeoff").set_index("max_attempts")
    calls = (
        extraction.mean_attempts * (extraction.accepted + extraction.rejected)
    ).round()
    for attempt in (2, 3):
        values[f"e1_attempt_{attempt}_extra_calls"] = calls.diff()[attempt]
        for field in ("accepted", "prompt_chars"):
            values[f"e1_attempt_{attempt}_extra_{field}"] = extraction[field].diff()[
                attempt
            ]
    cleaning = json_report("prompt_cleaning")
    values["e1_chars_saved"] = cleaning["chars_before"] - cleaning["chars_after"]
    values["e1_reduction_pct"] = (
        100 * values["e1_chars_saved"] / cleaning["chars_before"]
    )

    choice = json_report("rag_choice")
    retrieval = csv_report("retrieval_eval").set_index(["strategy", "k", "threshold"])
    low = retrieval.loc["article", 3, 0.15]
    selected = retrieval.loc[choice["strategy"], choice["k"], choice["threshold"]]
    values["e2_fewer_correct_answers"] = low.correct_answers - selected.correct_answers
    values["e2_fewer_wrong_answers"] = low.wrong_answers - selected.wrong_answers
    values["e2_more_over_refusals"] = selected.over_refusals - low.over_refusals
    answerable = selected.correct_answers + selected.over_refusals
    for strategy in ("article", "window"):
        values[f"e2_{strategy}_top_hits"] = round(
            answerable * choice[f"hit_at_1_{strategy}"]
        )
    values["e2_extra_window_hits"] = (
        values["e2_window_top_hits"] - values["e2_article_top_hits"]
    )
    ablation = csv_report("prompt_ablation").set_index("variant")
    for field in ("hallucinations", "injections_obeyed"):
        values[f"e3_fewer_{field}"] = (
            ablation.loc["bare", field] - ablation.loc["six_rules", field]
        )
    queue = json_report("queue_evaluation")
    values["e4_churn_gain_pp"] = 100 * (
        queue["risk_aware_churn_rate"] - queue["urgency_only_churn_rate"]
    )
    values["e4_fewer_subscribers"] = (
        queue["urgency_only_distinct_subscribers"]
        - queue["risk_aware_distinct_subscribers"]
    )
    values["e4_lift"] = queue["risk_aware_churn_rate"] / queue["base_churn_rate"]

    report = pd.DataFrame(values.items(), columns=["name", "value"])
    report.to_csv(
        OUT / "readme_numbers.csv",
        index=False,
        float_format="%.12g",
        lineterminator="\n",
    )


if __name__ == "__main__":
    main()

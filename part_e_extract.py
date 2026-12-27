import json
from pathlib import Path
import pandas as pd
from mock_llm import mock_extract
from contract import build_prompt, clean_for_prompt, parse, check


def extract(ticket_id, text, max_attempts):
    feedback = ""
    chars = 0
    for attempt in range(1, max_attempts + 1):
        prompt = build_prompt(text, feedback)
        chars += len(prompt)
        raw = mock_extract(prompt, ticket_id, attempt)
        try:
            result = parse(raw)
        except ValueError as error:
            reason = "parse"
            problem = str(error)
        else:
            problems = check(result)
            if not problems:
                return (
                    ticket_id,
                    "accepted",
                    attempt,
                    "",
                    result["issue_type"],
                    result["urgency"],
                ), chars
            reason = "validation"
            problem = ", ".join(problems)
        feedback = "Your previous response was invalid: " + problem
    return (ticket_id, "rejected", max_attempts, reason, "", ""), chars


if __name__ == "__main__":
    out = Path("outputs")
    sample = pd.read_csv("data/clean/tickets.csv").sort_values("ticket_id").head(300)
    before = int(sample.text.str.len().sum())
    sample["text"] = sample.text.map(clean_for_prompt)
    after = int(sample.text.str.len().sum())
    (out / "prompt_cleaning.json").write_text(
        json.dumps(
            dict(
                chars_before=before,
                chars_after=after,
                reduction_pct=100 * (before - after) / before,
            ),
            indent=2,
        )
    )
    comparisons = []
    for limit in [1, 2, 3]:
        rows = []
        chars = 0
        for ticket in sample.itertuples():
            row, cost = extract(ticket.ticket_id, ticket.text, limit)
            rows.append(row)
            chars += cost
        results = pd.DataFrame(
            rows,
            columns="ticket_id status attempts failure_reason issue_type urgency".split(),
        )
        accepted = results[results.status == "accepted"]
        comparisons.append(
            (
                limit,
                len(accepted),
                len(results) - len(accepted),
                results.attempts.mean(),
                chars,
            )
        )
        if limit == 2:
            results.to_csv(out / "extraction_results.csv", index=False)
            labels = accepted.merge(sample, on="ticket_id")
            expected = labels.category.replace(
                {"sim": "technical", "router": "technical", "roaming": "technical"}
            )
            quality = dict(
                accepted=len(labels),
                issue_type_agreement=float((expected == labels.issue_type).mean()),
            )
            (out / "extraction_quality.json").write_text(json.dumps(quality, indent=2))
    pd.DataFrame(
        comparisons,
        columns="max_attempts accepted rejected mean_attempts prompt_chars".split(),
    ).to_csv(out / "extraction_tradeoff.csv", index=False)

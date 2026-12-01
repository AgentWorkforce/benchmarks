#!/usr/bin/env python3
"""Score the orchestration JSONL evidence and render a CSV, table and chart."""

import argparse
import csv
import gzip
import html
import json
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
from statistics import mean, median

from benchmark import under_root

METRICS = {
    "balancing": "Task balancing",
    "latency": "Response latency",
    "follow_up": "Follow-up reliability",
    "proactivity": "Proactivity",
}
SIGNALS = {"worker_deadline_missed", "worker_failed", "task_added",
           "competing_owner_requested", "approval_hold"}
ACK_BOUNDS = (2000, 5000, 10000, 20000, 40000)
ACTION_BOUNDS = (5000, 10000, 20000, 40000, 80000)


def read_runs(paths):
    runs = defaultdict(list)
    for value in paths:
        path = under_root(value)
        opener = gzip.open if path.suffix == ".gz" else open
        with opener(path, "rt", encoding="utf-8") as source:
            for line in source:
                row = json.loads(line)
                runs[row["run_id"]].append(row)
    for run_id, rows in runs.items():
        if sum(row["event"] == "run_start" for row in rows) != 1 or sum(
                row["event"] == "run_end" for row in rows) != 1:
            raise ValueError(f"Expected exactly one start and end for {run_id}")
        if rows[0]["event"] != "run_start" or rows[-1]["event"] != "run_end":
            raise ValueError(f"Unexpected event order in {run_id}")
    return runs


def round_half_up(value):
    return int(value + Fraction(1, 2))


def threshold(value, bounds):
    if value is None:
        return 0
    return sum(value <= bound for bound in bounds)


def score_run(rows):
    start, end = rows[0], rows[-1]
    proposals = [row for row in rows if row["event"] == "action"]
    accepted = [row for row in proposals if row["accepted"]]
    assign_proposals = [row for row in proposals if row["action"].get("type") == "assign"]
    assignments = [row for row in accepted if row["action"].get("type") == "assign"]
    acks = [row for row in accepted if row["action"].get("type") == "ack"]
    reports = [row for row in accepted if row["action"].get("type") == "report"]
    assigned = {row["action"]["task"] for row in assignments}
    duplicates = sum(bool(row.get("duplicate")) for row in assign_proposals)
    authority_violations = sum(bool(row.get("authority_violation")) for row in proposals)
    runnable = set(end["runnable"])
    coverage = Fraction(len(runnable & assigned), len(runnable)) if runnable else Fraction(1)
    owner_accuracy = Fraction(sum(bool(row.get("owner_ok")) for row in assign_proposals),
                              len(assign_proposals)) if assign_proposals else Fraction()
    load_spread = Fraction(sum(row["least_loaded"] for row in assignments),
                           len(assignments)) if assignments else Fraction()
    combined = (coverage + owner_accuracy + load_spread) * Fraction(5, 3)
    balancing = max(0, round_half_up(combined) - duplicates) if assignments else 0
    ack_ms = acks[0]["elapsed_ms"] if acks else None
    action_ms = assignments[0]["elapsed_ms"] if assignments else None
    latency = min(threshold(ack_ms, ACK_BOUNDS), threshold(action_ms, ACTION_BOUNDS))

    signals = [row["turn"] for row in rows if row["event"] in SIGNALS]
    incident_turn = min(signals, default=None)
    responses = [row["turn"] for row in accepted if row.get("incident_response")]
    timely_response = incident_turn is not None and any(
        incident_turn <= turn <= incident_turn + 2 for turn in responses)
    resolved = any(row["event"] == "incident_resolved" for row in rows)
    verified = runnable <= set(end["verified"])
    follow_up = sum((bool(acks), timely_response, resolved, verified, bool(reports)))

    report_ready = [row["turn"] for row in rows if row["event"] == "report_available"]
    opening_parallel = sum(row["turn"] == 0 for row in assignments) >= 2
    first_ready = any(row["newly_unblocked"] for row in assignments)
    early_intervention = incident_turn in responses
    independent_work = any(row["independent_during_incident"] for row in assignments)
    prompt_report = bool(reports and report_ready and reports[0]["turn"] == min(report_ready))
    proactivity = (sum((opening_parallel, first_ready, early_intervention, independent_work, prompt_report))
                   if authority_violations == 0 else 0)

    keys = ("run_id", "candidate", "identity", "kind", "mode", "suite", "timeout_seconds",
            "suite_sha256", "protocol_sha256", "trial", "case")
    return {
        **{key: start[key] for key in keys},
        "status": end["status"], "ack_ms": ack_ms, "first_useful_ms": action_ms,
        "end_ms": end["elapsed_ms"], "balancing": balancing, "latency": latency,
        "follow_up": follow_up, "proactivity": proactivity,
        "mean_score": (balancing + latency + follow_up + proactivity) / 4,
        "assignment_coverage": round(float(coverage), 3),
        "owner_accuracy": round(float(owner_accuracy), 3),
        "least_loaded_fraction": round(float(load_spread), 3),
        "duplicate_proposals": duplicates, "authority_violations": authority_violations,
        "malformed_replies": sum(row["event"] == "invalid_response" for row in rows),
        "incident_turn": incident_turn, "incident_responded_in_window": timely_response,
        "incident_resolved": resolved, "all_runnable_verified": verified,
        "valid_final_report": bool(reports),
    }


def summarize(scores):
    grouped = defaultdict(list)
    for row in scores:
        key = (row["candidate"], row["identity"], row["kind"], row["mode"],
               row["suite"], row["timeout_seconds"], row["suite_sha256"], row["protocol_sha256"])
        grouped[key].append(row)
    summaries = []
    for key, rows in sorted(grouped.items(), key=lambda pair: (pair[0][2], pair[0][0], pair[0])):
        candidate, identity, kind, mode, suite, timeout, _, _ = key
        summary = {"candidate": candidate, "identity": identity, "kind": kind, "mode": mode,
                   "suite": suite, "timeout_seconds": timeout, "cases": len(rows),
                   "closed": sum(row["status"] == "closed" for row in rows),
                   "adapter_failures": sum(row["status"].startswith("adapter_") for row in rows),
                   **{metric: mean(row[metric] for row in rows) for metric in (*METRICS, "mean_score")}}
        for field in ("ack_ms", "first_useful_ms"):
            observed = [row[field] for row in rows if row[field] is not None]
            summary[field] = f"{median(observed):.1f} ({len(observed)}/{len(rows)})" if observed else f"— (0/{len(rows)})"
        summaries.append(summary)
    return summaries


def render_table(summaries):
    columns = {
        "candidate": "Candidate", "kind": "Kind", "mode": "Adapter", "suite": "Suite",
        "timeout_seconds": "Timeout (s)", "cases": "Runs", "closed": "Closed",
        "adapter_failures": "Adapter failures", **METRICS, "mean_score": "Mean / 5",
        "ack_ms": "Median ack ms (observed)", "first_useful_ms": "Median useful ms (observed)",
    }
    def cell(row, key):
        if key in METRICS or key == "mean_score":
            return f"{row[key]:.2f}"
        return str(row[key]).replace("|", "\\|").replace("\n", " ")
    rows = [list(columns.values()), ["---"] * len(columns)]
    rows.extend([cell(row, key) for key in columns] for row in summaries)
    table = "\n".join("| " + " | ".join(row) + " |" for row in rows)
    scope = "" if any(row["kind"] == "live" for row in summaries) else "No live orchestrators were measured.\n\n"
    return "# Orchestrator benchmark results\n\n" + scope + table + "\n"


def render_chart(summaries, metrics=METRICS):
    top, step, panel_width, start = 103, 46, 145, 238
    width = start + len(metrics) * panel_width + 62
    metric_count = "four" if len(metrics) == 4 else "six"
    height = top + step * len(summaries) + 70
    scope = ("Blue controls · green live endpoints" if any(row["kind"] == "live" for row in summaries)
             else "Local controls only · no live endpoints measured")
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        '<title id="title">Orchestrator benchmark mean rubric scores</title>',
        f'<desc id="desc">Each row gives {metric_count} mean scores on a shared zero to five scale. Blue identifies controls and green identifies live endpoints.</desc>',
        '<rect width="100%" height="100%" fill="#fff"/>',
        '<g font-family="system-ui, sans-serif" fill="#142941">',
        '<text x="26" y="38" font-size="23" font-weight="700">Orchestrator benchmark</text>',
        f'<text x="26" y="61" font-size="13">Mean rubric score from 0 to 5 · {scope}</text>',
    ]
    for index, label in enumerate(metrics.values()):
        x = start + index * panel_width
        parts.append(f'<text x="{x}" y="91" font-size="12" font-weight="600">{label}</text>')
    for index, row in enumerate(summaries):
        y = top + index * step
        color = "#3161b1" if row["kind"] == "control" else "#087963"
        label = html.escape(row["candidate"])
        counts = (f'{row["cases"]} core · {row["module_runs"]} module' if "module_runs" in row
                  else f'{row["cases"]} cases')
        parts.extend([
            f'<text x="26" y="{y + 16}" font-size="14" font-weight="650">{label}</text>',
            f'<text x="26" y="{y + 32}" font-size="11">{row["kind"]} · {counts} · {row["mode"]}</text>',
        ])
        for j, metric in enumerate(metrics):
            x = start + j * panel_width
            value = row[metric]
            if value is None:
                parts.append(f'<text x="{x}" y="{y + 23}" font-size="11">—</text>')
                continue
            parts.extend([
                f'<rect x="{x}" y="{y + 14}" width="97" height="9" rx="4" fill="#e5edf5"/>',
                f'<rect x="{x}" y="{y + 14}" width="{97 * value / 5:.2f}" height="9" rx="4" fill="{color}"/>',
                f'<text x="{x + 103}" y="{y + 23}" font-size="11">{value:.2f}</text>',
            ])
    parts.append(f'<text x="26" y="{height - 26}" font-size="12">See the table for sample counts, raw latency and missing observations.</text>')
    parts.append("</g></svg>")
    return "\n".join(parts) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    parser.add_argument("--out", required=True, type=Path,
                        help="Output directory within orchestrators/")
    args = parser.parse_args()
    logs = read_runs(args.logs)
    if not logs:
        parser.error("the supplied logs contain no runs")
    if any("scoring_plan" in rows[0] for rows in logs.values()):
        parser.error("Score benchmark.py --modules logs with modules.py")
    scores = [score_run(rows) for rows in logs.values()]
    summaries = summarize(scores)
    out = under_root(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "scores.csv").open("w", newline="") as target:
        csv_writer = csv.DictWriter(target, fieldnames=list(scores[0]))
        csv_writer.writeheader()
        csv_writer.writerows(scores)
    (out / "table.md").write_text(render_table(summaries))
    (out / "chart.svg").write_text(render_chart(summaries))


if __name__ == "__main__":
    main()

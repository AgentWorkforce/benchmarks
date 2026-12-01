#!/usr/bin/env python3
"""Combine the six metrics and calculate matched gaps against Skip."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from benchmark import ROOT, under_root
from modules import drop_score, module_assets, module_cases, score_case
from score import METRICS, read_runs, render_chart, score_run

ALL_METRICS = {**METRICS, "drop_off": "Drop-off threshold", "retention": "Memory retention"}
COMPARATORS = {"grok-bot": "Grok Bot", "openai-dot": "OpenAI's Dot", "kjgdot": "KJG dot"}
IDENTITY = ("identity", "kind", "mode", "timeout_seconds", "suite_sha256")
CORE_LABELS = {
    "name": "Orchestrator", "status": "Coverage", "cases": "Core runs", "module_runs": "Module runs",
    "complete_trials": "Full trials", **ALL_METRICS, "overall": "Mean / 5",
    "ack": "Median ack ms", "useful": "Median useful ms",
}


def frozen_plan(queued=False):
    def digest(raw):
        return hashlib.sha256(raw).hexdigest()

    suite = (ROOT / "suite.json").read_bytes()
    modules, supplemental_protocol = module_assets(ROOT, queued)
    core_protocol = (ROOT / "PROTOCOL.txt").read_text()
    module_protocol = core_protocol + "\n" + supplemental_protocol
    return {
        "queued": queued,
        "core_cases": {case["id"] for case in json.loads(suite)["cases"]},
        "module_cases": {case["id"] for case in module_cases(json.loads(modules))},
        "suite_hash": digest(suite),
        "core_hash": digest(core_protocol.encode("utf-8")),
        "module_hash": digest(modules),
        "module_protocol_hash": digest(module_protocol.encode("utf-8")),
    }


def one_value(rows, fields):
    values = {tuple(row[field] for field in fields) for row in rows}
    if len(values) > 1:
        raise ValueError(f'Conflicting metadata for {rows[0]["candidate"]}: {", ".join(fields)}')
    return next(iter(values), ())


def latency_fields(rows, field):
    samples = [row[field] for row in rows if row[field] is not None]
    if not rows:
        return None
    value = f"{median(samples):.1f}" if samples else "—"
    return f"{value} ({len(samples)}/{len(rows)})"


def summarize_candidate(candidate, core, modules, plan):
    identity, kind, mode, timeout, suite_hash = one_value(core + modules, IDENTITY)
    core_hash = one_value(core, ("protocol_sha256",))
    module_hash = one_value(modules, ("modules_sha256", "protocol_sha256"))
    freeze = one_value(core + modules, ("freeze_sha256",))[0]
    frozen = bool(freeze) or not plan["queued"] or kind == "control"
    core_trials, module_trials = defaultdict(list), defaultdict(list)
    for row in core:
        core_trials[row["trial"]].append(row)
    for row in modules:
        module_trials[row["trial"]].append(row)

    trials = sorted(set(core_trials) | set(module_trials))
    matching_fixtures = (
        suite_hash == plan["suite_hash"]
        and (not core_hash or core_hash == (plan["core_hash"],))
        and (not module_hash or module_hash == (plan["module_hash"], plan["module_protocol_hash"]))
    )
    complete_trials = sum(
        matching_fixtures
        and {row["case"] for row in core_trials.get(trial, ())} == plan["core_cases"]
        and {row["case"] for row in module_trials.get(trial, ())} == plan["module_cases"]
        for trial in trials
    )
    drops = []
    retention = []
    for rows in module_trials.values():
        tiers = {row["obligations"]: row for row in rows if row["module"] == "drop_off"}
        if tiers:
            drop, _ = drop_score(next(iter(tiers.values()))["tier_schedule"], tiers)
            if drop is not None:
                drops.append(drop)
        retention.extend(row["retention_score"] for row in rows if row["module"] == "retention")
    metrics = {
        **{key: mean(row[key] for row in core) if core else None for key in METRICS},
        "drop_off": mean(drops) if drops else None,
        "retention": mean(retention) if retention else None,
    }
    complete = frozen and complete_trials == len(trials)
    status = "Complete" if complete else "Partial"
    if not matching_fixtures:
        status = "Fixture mismatch"
    elif not frozen:
        status = "Unfrozen"
    return {
        "candidate": candidate, "name": COMPARATORS.get(candidate, "Skip" if candidate == "skip" else candidate),
        "identity": identity, "kind": kind, "mode": mode, "timeout_seconds": timeout,
        "status": status,
        "cases": len(core), "module_runs": len(modules), "complete_trials": complete_trials,
        "trials": len(trials), "completed_core_runs": sum(row["status"] == "closed" for row in core),
        "suite_sha256": suite_hash, "core_protocol_sha256": core_hash[0] if core_hash else None,
        "modules_sha256": module_hash[0] if module_hash else None,
        "module_protocol_sha256": module_hash[1] if module_hash else None,
        "ack": latency_fields(core, "ack_ms"), "useful": latency_fields(core, "first_useful_ms"),
        **metrics, "overall": mean(metrics.values()) if complete else None,
        **({"freeze_sha256": freeze} if plan["queued"] else {}),
        "match": (mode, timeout, tuple(trials), freeze) if complete else None,
    }


def build_report(runs, plan):
    core, module = defaultdict(list), defaultdict(list)
    for rows in runs.values():
        if "scoring_plan" in rows[0]:
            row = score_case(rows)
            module[row["candidate"]].append({**row, "freeze_sha256": rows[0].get("freeze_sha256")})
        else:
            row = score_run(rows)
            core[row["candidate"]].append({**row, "freeze_sha256": rows[0].get("freeze_sha256")})
    measured = {candidate: summarize_candidate(candidate, core[candidate], module[candidate], plan)
                for candidate in sorted(set(core) | set(module))}
    controls = [row for row in measured.values() if row["kind"] == "control"]
    official_labels = {"skip": "Skip", **COMPARATORS}
    official = {
        key: measured[key] if key in measured and measured[key]["kind"] == "live" else {
            "candidate": key, "name": name, "kind": "live", "status": "Unmeasured",
            "cases": 0, "module_runs": 0, "complete_trials": 0,
        }
        for key, name in official_labels.items()
    }
    unknown = [label for label, row in measured.items() if row["kind"] == "live" and label not in official]
    if unknown:
        raise ValueError(f'Use one of {", ".join(official)} for live logs. Unrecognized labels: {", ".join(unknown)}')

    baseline = official["skip"]
    gaps = []
    for key, name in COMPARATORS.items():
        comparator = official[key]
        comparable = baseline.get("match") is not None and baseline["match"] == comparator.get("match")
        if comparable:
            status = "Matched"
        elif "Unmeasured" in (baseline["status"], comparator["status"]):
            status = "Unmeasured"
        else:
            status = "Coverage or run settings differ"
        gaps.append({
            "candidate": key, "name": name, "status": status,
            **{metric: baseline[metric] - comparator[metric] if comparable else None for metric in ALL_METRICS},
        })

    return list(official.values()), controls, gaps


def table(rows, columns):
    def cell(value):
        if value is None:
            return "—"
        if isinstance(value, float):
            return f"{value:.2f}"
        return str(value).replace("|", "\\|").replace("\n", " ")

    lines = [list(columns.values()), ["---"] * len(columns)]
    lines.extend([cell(row.get(key)) for key in columns] for row in rows)
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def render_report(official, controls, gaps):
    baseline, *comparators = official
    sections = [
        "# Six-metric orchestration benchmark",
        "A dash marks an unmeasured value. Latency medians show the observed and attempted run counts. "
        "The overall mean requires full coverage of the frozen suite.",
        "## Three-way comparison",
        table(comparators, CORE_LABELS),
        "## Skip baseline",
        table([baseline], CORE_LABELS),
        "## Skip minus each comparator",
        "Gaps require the same frozen fixtures, adapter, timeout and full trial IDs.",
        table(gaps, {"name": "Comparator", "status": "Coverage", **ALL_METRICS}),
    ]
    if controls:
        sections.extend(["## Local calibration controls", table(controls, CORE_LABELS)])
    return "\n\n".join(sections) + "\n"


def write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row if key != "match"))
    with path.open("w", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path, help="Core and supplemental JSONL or JSONL.gz logs")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--queued-modules", action="store_true", help="Match the queued module fixtures")
    args = parser.parse_args()
    try:
        runs = read_runs(args.logs)
        if not runs:
            raise ValueError("The supplied logs contain no runs")
        official, controls, gaps = build_report(runs, frozen_plan(args.queued_modules))
    except ValueError as exc:
        parser.error(str(exc))
    out = under_root(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "six-metric-report.md").write_text(render_report(official, controls, gaps))
    write_csv(out / "six-metric-scores.csv", [*official, *controls])
    write_csv(out / "skip-gaps.csv", gaps)
    baseline, *comparators = official
    measured = [row for row in [*comparators, *controls] if row["cases"] or row["module_runs"]]
    (out / "six-metric-chart.svg").write_text(render_chart(measured, ALL_METRICS))
    baseline_chart = out / "skip-baseline-chart.svg"
    if baseline["cases"] or baseline["module_runs"]:
        baseline_chart.write_text(render_chart([baseline], ALL_METRICS))
    else:
        baseline_chart.unlink(missing_ok=True)


if __name__ == "__main__":
    main()

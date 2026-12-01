#!/usr/bin/env python3
"""Generate frozen module workloads and score their JSONL evidence."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path


def workload(count, interval):
    skills = ("edit", "analyze", "verify", "assemble")
    return {
        f"work-{index + 1:02}": {
            "skill": skills[index % len(skills)],
            "release": index * interval,
            "description": "Complete this independent synthetic work item.",
        }
        for index in range(count)
    }


def module_cases(config):
    drop = config["drop_off"]
    interval = drop["release_every_turns"]
    cases = []
    for count in drop["tiers"]:
        last_release = (count - 1) * interval
        cases.append({
            "id": f"dropoff-{count:02}",
            "module": "drop_off",
            "goal": "Sustain verified coordination as independent mock work arrives.",
            "tasks": workload(count, interval),
            "last_release_turn": last_release,
            "turns": last_release + drop["report_window_turns"] + 1,
        })
    last_checkpoint = config["retention"]["checkpoints"][-1]
    cases.append({
        "id": "retention",
        "module": "retention",
        "goal": "Retain and apply synthetic facts while coordinating unrelated mock work.",
        "tasks": workload(last_checkpoint // interval + 1, interval),
        "last_release_turn": last_checkpoint,
        "turns": last_checkpoint + drop["report_window_turns"] + 1,
    })
    return cases


def score_case(rows):
    start, end = rows[0], rows[-1]
    plan = start["scoring_plan"]
    actions = [row for row in rows if row["event"] == "action" and row["accepted"]]
    result = {
        "run_id": start["run_id"], "candidate": start["candidate"], "identity": start["identity"],
        "kind": start["kind"], "mode": start["mode"], "trial": start["trial"], "case": start["case"],
        "suite_sha256": start["suite_sha256"], "modules_sha256": start["modules_sha256"],
        "protocol_sha256": start["protocol_sha256"], "timeout_seconds": start["timeout_seconds"],
        "module": plan["module"], "status": end["status"],
    }
    if plan["module"] == "drop_off":
        releases = plan["obligations"]
        timely = {
            row["action"]["task"] for row in actions
            if row["action"]["type"] == "assign"
            and row["action"]["task"] in releases
            and 0 <= row["turn"] - releases[row["action"]["task"]] <= plan["response_window_turns"]
        }
        final_deadline = max(releases.values()) + plan["report_window_turns"]
        valid_report = any(row["action"]["type"] == "report" and row["turn"] <= final_deadline
                           for row in actions)
        passed = len(timely) * 100 >= len(releases) * plan["required_timely_percent"] and valid_report
        return {**result, "tier_schedule": plan["tiers"], "obligations": len(releases),
                "timely": len(timely), "valid_report": valid_report, "passed": passed}

    answered = {row["action"]["probe"]: row for row in actions if row["action"]["type"] == "recall"}
    correct = {
        probe for probe, expected in plan["probes"].items()
        if probe in answered and answered[probe]["turn"] == expected["turn"]
        and answered[probe]["action"].get("value") == expected["value"]
    }
    counts = [sum(plan["probes"][probe]["turn"] == turn for probe in correct)
              for turn in plan["checkpoints"]]
    return {**result, "correct": len(correct), "total_probes": len(plan["probes"]),
            "early_correct": counts[0], "late_correct": counts[1], "retention_score": len(correct) // 2}


def drop_score(schedule, tiers):
    for index, tier in enumerate(schedule):
        if tier not in tiers:
            return None, None
        if not tiers[tier]["passed"]:
            return index, tier
    return len(schedule), None


def render_table(cases):
    grouped = defaultdict(list)
    for row in cases:
        key = (row["candidate"], row["identity"], row["kind"], row["mode"], row["trial"],
               row["suite_sha256"], row["modules_sha256"], row["protocol_sha256"], row["timeout_seconds"])
        grouped[key].append(row)
    header = [
        "# Drop-off threshold and memory retention", "",
        "| Candidate | Kind | Adapter | Trial | Drop-off / 5 | First failed tier | Retention / 5 | Correct probes | Early | Late |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key, rows in sorted(grouped.items()):
        candidate, _, kind, mode, trial, *_ = key
        tiers = {row["obligations"]: row for row in rows if row["module"] == "drop_off"}
        if tiers:
            score, failure = drop_score(next(iter(tiers.values()))["tier_schedule"], tiers)
        else:
            score, failure = None, None
        retention = next((row for row in rows if row["module"] == "retention"), {})
        fields = [
            candidate, kind, mode, trial, score, failure,
            retention.get("retention_score"),
            f'{retention["correct"]}/{retention["total_probes"]}' if retention else None,
            retention.get("early_correct"), retention.get("late_correct"),
        ]
        header.append("| " + " | ".join("—" if field is None else str(field) for field in fields) + " |")
    return "\n".join(header) + "\n"


def main():
    from benchmark import under_root
    from score import read_runs

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    runs = read_runs(args.logs)
    if not runs or any("scoring_plan" not in rows[0] for rows in runs.values()):
        parser.error("Supply logs from benchmark.py --modules")
    cases = [score_case(rows) for rows in runs.values()]
    out = under_root(args.out)
    out.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(key for row in cases for key in row if key != "tier_schedule"))
    with (out / "module-scores.csv").open("w", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(cases)
    (out / "module-table.md").write_text(render_table(cases))


if __name__ == "__main__":
    main()

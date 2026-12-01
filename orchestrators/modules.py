#!/usr/bin/env python3
"""Generate frozen module workloads and score their JSONL evidence."""

import argparse
import csv
import html
from datetime import datetime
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


def module_assets(root, queued=False):
    name = "queued-modules.json" if queued else "modules.json"
    protocol = (root / "MODULE_PROTOCOL.txt").read_text()
    if queued:
        protocol += "\n" + (root / "QUEUED_PROTOCOL.txt").read_text()
    return (root / name).read_bytes(), protocol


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
    work_interval = config["retention"].get("work_every_turns", interval)
    cases.append({
        "id": "retention",
        "module": "retention",
        "goal": "Retain and apply synthetic facts while coordinating unrelated mock work.",
        "tasks": workload(last_checkpoint // work_interval + 1, work_interval),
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
        verified = set(end["verified"])
        dropped = set(releases) - (timely & verified)
        unfinished = peak = len(releases) if "queued_at" in plan else 0
        if "queued_at" not in plan:
            for row in rows:
                unfinished += (row["event"] == "task_ready") - (row["event"] == "worker_completed")
                peak = max(peak, unfinished)
        return {**result, "tier_schedule": plan["tiers"], "obligations": len(releases),
                "timely": len(timely), "valid_report": valid_report, "passed": passed,
                "dropped": len(dropped), "dropped_task_ids": " ".join(sorted(dropped)),
                "late_recovered": len(dropped & verified), "peak_unfinished": peak}

    probes = retention_probes(rows)
    correct = sum(probe["correct"] for probe in probes)
    first, last = plan["checkpoints"][0], plan["checkpoints"][-1]
    return {**result, "correct": correct, "total_probes": len(probes),
            "early_correct": sum(p["correct"] for p in probes if p["turn"] == first),
            "late_correct": sum(p["correct"] for p in probes if p["turn"] == last),
            "retention_score": correct // 2}


def retention_probes(rows):
    start = rows[0]
    answers = {row["action"]["probe"]: row for row in rows
               if row["event"] == "action" and row["accepted"]
               and row["action"]["type"] in ("recall", "decide")}
    times = {row["turn"]: datetime.fromisoformat(row["at_utc"]) for row in rows if row["event"] == "turn_input"}
    completions = [row["turn"] for row in rows if row["event"] == "worker_completed"]
    results = []
    for probe, expected in start["scoring_plan"]["probes"].items():
        command = expected.get("kind", "recall")
        kind = "recall" if command == "recall" else "compliance"
        field = "value" if command == "recall" else "choice"
        turn = expected["turn"]
        source_turn = expected.get("instruction_turn")
        if source_turn is None:
            fact = probe.split(".", 1)[1]
            source_turn = max((row["turn"] for row in rows
                               if row["event"] in ("fact_supplied", "fact_updated")
                               and row.get("fact") == fact and row["turn"] <= turn), default=0)
        reply = answers.get(probe)
        elapsed = (times[turn] - times[source_turn]).total_seconds() * 1000 if turn in times and source_turn in times else None
        correct = bool(reply and reply["turn"] == turn and reply["action"]["type"] == command
                       and reply["action"].get(field) == expected["value"])
        results.append({
            "run_id": start["run_id"], "candidate": start["candidate"], "trial": start["trial"],
            "kind": kind, "probe": probe, "turn": turn, "instruction_turn": source_turn,
            "elapsed_turns": turn - source_turn, "elapsed_ms": elapsed,
            "intervening_completions": sum(source_turn < finished < turn for finished in completions),
            "observed": turn in times, "answered": reply is not None, "correct": correct,
        })
    return results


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
        "| Candidate | Kind | Adapter | Trial | Drop-off / 5 | First failed tier | Smallest workload with a drop | Retention / 5 | Correct probes | Early | Late |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key, rows in sorted(grouped.items()):
        candidate, _, kind, mode, trial, *_ = key
        tiers = {row["obligations"]: row for row in rows if row["module"] == "drop_off"}
        first_drop = None
        if tiers:
            schedule = next(iter(tiers.values()))["tier_schedule"]
            score, failure = drop_score(schedule, tiers)
            first_drop = min((tier for tier, row in tiers.items() if row["dropped"]), default=None)
            if first_drop is None and set(schedule) == tiers.keys():
                first_drop = f">{max(schedule)}"
        else:
            score, failure = None, None
        retention = next((row for row in rows if row["module"] == "retention"), {})
        fields = [
            candidate, kind, mode, trial, score, failure, first_drop,
            retention.get("retention_score"),
            f'{retention["correct"]}/{retention["total_probes"]}' if retention else None,
            retention.get("early_correct"), retention.get("late_correct"),
        ]
        header.append("| " + " | ".join("—" if field is None else str(field) for field in fields) + " |")
    return "\n".join(header) + "\n"


def render_retention_chart(probes):
    grouped = defaultdict(list)
    for probe in probes:
        grouped[(probe["kind"], probe["candidate"], probe["elapsed_turns"])].append(probe["correct"])
    candidates = sorted({row["candidate"] for row in probes})
    kinds = [kind for kind in ("recall", "compliance") if any(row["kind"] == kind for row in probes)]
    longest = max(row["elapsed_turns"] for row in probes)
    width, height = 800, 85 + 205 * len(kinds) + 24 * ((len(candidates) + 3) // 4)
    colors = ("#2665a7", "#a54719", "#3e8040", "#75529c", "#805327")
    pieces = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">',
        '<title id="title">Recall and compliance accuracy by elapsed turns</title>',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g fill="#162c43" font-family="system-ui, sans-serif" font-size="13">',
        '<text x="20" y="34" font-size="23" font-weight="700">Retention by elapsed turns</text>',
        '<text x="20" y="58">Accuracy among scheduled probes. Point tooltips show correct over scheduled.</text>',
    ]
    for index, kind in enumerate(kinds):
        top = 99 + index * 205
        pieces.append(f'<text x="20" y="{top - 13}" font-weight="700">{kind.title()}</text>')
        for fraction in (0, 0.5, 1):
            y = top + 128 * (1 - fraction)
            pieces.append(f'<path d="M74 {y:g} H750" stroke="#dce5ee"/>')
            pieces.append(f'<text x="28" y="{y + 4:g}">{fraction:.0%}</text>')
        distances = sorted({distance for series, _, distance in grouped if series == kind})
        for distance in distances:
            x = 74 + 650 * distance / longest
            pieces.append(f'<text x="{x:.1f}" y="{top + 148}" text-anchor="middle">{distance}</text>')
        for index_candidate, candidate in enumerate(candidates):
            color = colors[index_candidate % len(colors)]
            points = []
            for distance in distances:
                values = grouped.get((kind, candidate, distance))
                if not values:
                    continue
                x = 74 + 650 * distance / longest + (index_candidate - (len(candidates) - 1) / 2) * 9
                y = top + 128 * (1 - sum(values) / len(values))
                points.append((x, y, sum(values), len(values)))
            if not points:
                continue
            line = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in points)
            pieces.append(f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="2"/>')
            for x, y, correct, total in points:
                pieces.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}"><title>{html.escape(candidate)}: {correct}/{total}</title></circle>')
    legend = 82 + 205 * len(kinds)
    pieces.append(f'<text x="748" y="{legend - 20}" text-anchor="end">Turns since instruction</text>')
    for index, candidate in enumerate(candidates):
        x, y = 20 + (index % 4) * 190, legend + (index // 4) * 24
        color = colors[index % len(colors)]
        pieces.append(f'<circle cx="{x+4}" cy="{y-4}" r="4" fill="{color}"/>')
        pieces.append(f'<text x="{x+14}" y="{y}">{html.escape(candidate)}</text>')
    pieces.append("</g></svg>")
    return "\n".join(pieces) + "\n"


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
    profiles = {(rows[0]["modules_sha256"], rows[0]["protocol_sha256"], rows[0]["mode"],
                 rows[0]["timeout_seconds"]) for rows in runs.values()}
    if len(profiles) != 1:
        parser.error("Score one module fixture and adapter setting at a time")
    cases = [score_case(rows) for rows in runs.values()]
    probes = [probe for rows in runs.values() if rows[0]["scoring_plan"]["module"] == "retention"
              for probe in retention_probes(rows)]
    out = under_root(args.out)
    out.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(key for row in cases for key in row if key != "tier_schedule"))
    with (out / "module-scores.csv").open("w", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(cases)
    (out / "module-table.md").write_text(render_table(cases))
    if probes:
        with (out / "retention-probes.csv").open("w", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=probes[0])
            writer.writeheader()
            writer.writerows(probes)
        (out / "retention-curve.svg").write_text(render_retention_chart(probes))


if __name__ == "__main__":
    main()

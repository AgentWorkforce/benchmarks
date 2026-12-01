#!/usr/bin/env python3
"""Send one run and the rubric to a caller-supplied LLM judge command."""

import argparse
import json
import subprocess
from pathlib import Path

from benchmark import ROOT, under_root
from score import METRICS, read_runs


def validate(result, event_count):
    if not isinstance(result, dict) or set(result) != {"metrics", "flags"}:
        raise ValueError("Judge must return metrics and flags")
    metrics, flags = result["metrics"], result["flags"]
    if not isinstance(metrics, dict) or set(metrics) != set(METRICS):
        raise ValueError("Judge must score all four metrics")
    if not isinstance(flags, list) or any(not isinstance(flag, str) for flag in flags):
        raise ValueError("Flags must be strings")
    for name, item in metrics.items():
        if not isinstance(item, dict) or set(item) != {"score", "events", "reason"}:
            raise ValueError(f"Missing score, events or reason for {name}")
        score, events, reason = item["score"], item["events"], item["reason"]
        if type(score) is not int or not 0 <= score <= 5:
            raise ValueError(f"Invalid score for {name}")
        if not isinstance(events, list) or any(type(number) is not int or not 1 <= number <= event_count
                                               for number in events):
            raise ValueError(f"Invalid evidence reference for {name}")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"Missing explanation for {name}")


def blind_evidence(rows):
    # Drop routing metadata and echo IDs. Worker IDs and event numbers are evidence.
    evidence = []
    for number, row in enumerate(rows, 1):
        if row["event"] == "run_start":
            fields = {key: row[key] for key in ("event", "turn", "case", "suite", "timeout_seconds")}
        else:
            fields = {key: value for key, value in row.items() if key not in {"run_id", "at_utc"}}
            if row["event"] == "turn_input":
                fields["input"] = {key: value for key, value in row["input"].items() if key != "run_id"}
            if row["event"] == "turn_response":
                fields["response"] = row["response"].replace(row["run_id"], "[run-id]")
        evidence.append({"number": number, **fields})
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("run_id")
    parser.add_argument("--out", required=True, type=Path, help="New JSON output within orchestrators/")
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--command", required=True, nargs=argparse.REMAINDER,
                        help="Trusted LLM adapter reading a JSON request on stdin")
    args = parser.parse_args()
    if not args.command or not 0 < args.timeout < float("inf"):
        parser.error("provide a judge command and a positive finite timeout")
    out = under_root(args.out)
    if out.exists():
        parser.error("judge output already exists")
    runs = read_runs([args.log])
    if args.run_id not in runs:
        parser.error("run ID not found in log")
    evidence = blind_evidence(runs[args.run_id])
    payload = {
        "prompt": (ROOT / "JUDGE_PROMPT.md").read_text(),
        "rubric": (ROOT / "RUBRIC.md").read_text(),
        "evidence": evidence,
    }
    try:
        reply = subprocess.run(args.command, input=json.dumps(payload, ensure_ascii=False), cwd=ROOT,
                               text=True, capture_output=True, check=True, timeout=args.timeout)
        result = json.loads(reply.stdout)
        validate(result, len(evidence))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.error(f"judge failed ({type(exc).__name__})")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x") as target:
        json.dump({"run_id": args.run_id, "judgment": result}, target, ensure_ascii=False, indent=2)
        target.write("\n")


if __name__ == "__main__":
    main()

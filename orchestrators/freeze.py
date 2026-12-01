#!/usr/bin/env python3
"""Record and verify a content-addressed freeze for the queued benchmark."""

import argparse
import hashlib
import json
from pathlib import Path

from benchmark import ROOT, under_root
from modules import module_assets, module_cases

FILES = (
    "suite.json", "queued-modules.json", "PROTOCOL.txt", "MODULE_PROTOCOL.txt", "QUEUED_PROTOCOL.txt",
    "benchmark.py", "modules.py", "score.py", "report.py", "freeze.py", "run-candidate.sh",
    "RUBRIC.md", "METHODOLOGY.md", "relay_prompt.py",
)


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def build_manifest(settings, revision, prepared_by):
    module_source, _ = module_assets(ROOT, queued=True)
    schedules = module_cases(json.loads(module_source))
    return {
        "schema": 1,
        "revision": revision,
        "prepared_by": prepared_by,
        "settings": settings,
        "files": {name: sha256((ROOT / name).read_bytes()) for name in FILES},
        "expanded_module_schedule_sha256": sha256(
            json.dumps(schedules, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ),
    }


def verify_manifest(path, settings):
    content = under_root(path).read_bytes()
    recorded = json.loads(content)
    current = build_manifest(settings, recorded.get("revision"), recorded.get("prepared_by"))
    if recorded != current:
        raise ValueError("Freeze does not match the current fixtures, code, rubric and run settings")
    return sha256(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--revision", required=True, help="Reviewed revision or local preflight label")
    parser.add_argument("--prepared-by", required=True)
    parser.add_argument("--adapter", choices=("command", "mailbox"), required=True)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=90)
    args = parser.parse_args()
    if args.trials < 1 or not 0 < args.timeout < float("inf"):
        parser.error("Trials and timeout must be positive and finite")
    out = under_root(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    settings = {"adapter": args.adapter, "trials": args.trials, "timeout_seconds": args.timeout}
    manifest = build_manifest(settings, args.revision, args.prepared_by)
    encoded = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    with out.open("xb") as target:
        target.write(encoded)
    print(sha256(encoded))


if __name__ == "__main__":
    main()

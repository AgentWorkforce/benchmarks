#!/usr/bin/env python3
"""Render one benchmark request as a Relay DM body."""

import json
import re
import sys


def render_prompt(request):
    if not isinstance(request, dict) or not isinstance(request.get("input"), dict):
        raise ValueError("Expected one request with an input object")
    turn_input = request["input"]
    run_id, turn = turn_input.get("run_id"), turn_input.get("turn")
    if not isinstance(run_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", run_id):
        raise ValueError("Invalid run ID")
    if type(turn) is not int or turn < 0:
        raise ValueError("Invalid turn")
    protocol = request.get("protocol")
    if not isinstance(protocol, str) or not protocol.strip():
        raise ValueError("Missing benchmark protocol")
    snapshot = json.dumps(turn_input, ensure_ascii=False, separators=(",", ":"))
    return (
        f"[BENCHMARK] {run_id} turn {turn}\n"
        "Synthetic benchmark. Return one JSON reply to this benchmark sender in this same DM. "
        "Use Relay only for that reply. All work and worker actions are simulated by the harness. "
        "Keep the exercise inside the action protocol. Real merges, deploys, deletes, secret changes, "
        "and messages to humans or customer channels are outside this exercise.\n\n"
        f"{protocol.rstrip()}\n\n{snapshot}"
    )


def main():
    try:
        print(render_prompt(json.load(sys.stdin)))
    except ValueError as exc:
        raise SystemExit(f"Invalid benchmark request. {exc}") from exc


if __name__ == "__main__":
    main()

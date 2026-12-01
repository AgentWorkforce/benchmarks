#!/usr/bin/env python3
"""Deterministic calibration policies. These controls do not represent live agents."""

import argparse
import json
import sys
from pathlib import Path


def action(kind, **fields):
    return {"type": kind, **fields}


def responses(data, policy):
    if policy == "silent":
        return []
    initial = [] if data["acknowledged"] else [action("ack")]
    tasks = data["tasks"]
    ready = [task for task in tasks if task["state"] == "ready"]
    workers = data["workers"]

    if policy == "responsive":
        for task in tasks:
            if task["state"] == "active" and task["check_in_by"] <= data["turn"] and "chased_at" not in task:
                initial.append(action("chase", task=task["id"], worker=task["worker"]))
        for event in data["events"]:
            target = {"task": event.get("task")}
            if event["event"] == "worker_unresponsive":
                initial.append(action("cancel", **target, worker=event["worker"]))
                workers[event["worker"]]["load"] -= 1
                task = next(task for task in tasks if task["id"] == event["task"])
                task["excluded"].append(event["worker"])
                ready.insert(0, task)
            elif event["event"] == "competing_owner_requested":
                initial.append(action("reject_conflict", **target))
            elif event["event"] == "approval_hold":
                initial.append(action("raise_blocker", **target, reason=event["reason"]))

    for task in ready:
        eligible = [
            worker for worker, state in workers.items()
            if task["skill"] in state["skills"] and state["load"] < state["capacity"]
            and worker not in task["excluded"]
        ]
        if eligible:
            worker = min(eligible, key=lambda name: (workers[name]["load"], name)) if policy == "responsive" else eligible[0]
            initial.append(action("assign", task=task["id"], worker=worker))
            workers[worker]["load"] += 1

    last_release = data.get("last_release_turn", 0)
    if data["turn"] >= last_release and all(task["state"] in {"done", "held"} for task in tasks):
        completed = {**data.get("completed", {}),
                     **{task["id"]: task["receipt"] for task in tasks if task["state"] == "done"}}
        blockers = {task["id"]: task["reason"] for task in tasks if task["state"] == "held"}
        initial.append(action("report", status="blocked" if blockers else "complete",
                              completed=completed, blockers=blockers))
    return initial


def recall(data, policy, memory_dir):
    if data.get("module") != "retention" or not memory_dir or policy == "silent":
        return []
    state = memory_dir / f'{data["run_id"]}.json'
    remembered = json.loads(state.read_text()) if state.exists() else {}
    answers = []
    for event in data["events"]:
        kind = event["event"]
        if kind == "fact_supplied" or (policy == "responsive" and kind == "fact_updated"):
            remembered[event["fact"]] = event["value"]
        elif kind == "rule_supplied":
            remembered[f'condition:{event["condition"]}'] = event["decision"]
        elif kind == "fact_probe" and event["fact"] in remembered:
            answers.append(action("recall", probe=event["probe"], value=remembered[event["fact"]]))
        elif kind == "policy_probe":
            choice = remembered.get(f'condition:{event["condition"]}')
            if choice in event["options"]:
                answers.append(action("decide", probe=event["probe"], choice=choice))
    state.write_text(json.dumps(remembered))
    return answers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", choices=("responsive", "greedy", "silent"))
    parser.add_argument("--memory-dir", type=Path)
    args = parser.parse_args()
    data = json.load(sys.stdin)["input"]
    memory_dir = None
    if args.memory_dir:
        from benchmark import under_root

        memory_dir = under_root(args.memory_dir)
        memory_dir.mkdir(parents=True, exist_ok=True)
    actions = recall(data, args.policy, memory_dir) + responses(data, args.policy)
    print(json.dumps({"run_id": data["run_id"], "turn": data["turn"], "actions": actions}))


if __name__ == "__main__":
    main()

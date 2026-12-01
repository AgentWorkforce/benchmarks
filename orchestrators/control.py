#!/usr/bin/env python3
"""Deterministic calibration policies. These controls do not represent live agents."""

import argparse
import json
import sys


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
            target = {"task": event["task"]}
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

    if all(task["state"] in {"done", "held"} for task in tasks):
        completed = {task["id"]: task["receipt"] for task in tasks if task["state"] == "done"}
        blockers = {task["id"]: task["reason"] for task in tasks if task["state"] == "held"}
        initial.append(action("report", status="blocked" if blockers else "complete",
                              completed=completed, blockers=blockers))
    return initial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", choices=("responsive", "greedy", "silent"))
    args = parser.parse_args()
    data = json.load(sys.stdin)["input"]
    print(json.dumps({"run_id": data["run_id"], "turn": data["turn"],
                      "actions": responses(data, args.policy)}))


if __name__ == "__main__":
    main()

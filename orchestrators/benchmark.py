#!/usr/bin/env python3
"""Run a fixed, private orchestration suite against a JSON turn adapter."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ACTION_TYPES = ("ack", "assign", "chase", "cancel", "reject_conflict", "raise_blocker", "report")
WORKER_ACTIONS = ("assign", "chase", "cancel")


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def under_root(value):
    path = Path(value).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError(f"Keep benchmark files inside {ROOT}")
    return path


class Case:
    def __init__(self, config, scenario, run_id, adapter, log):
        self.config = config
        self.scenario = scenario
        self.adapter = adapter
        self.log = log
        self.run_id = run_id
        self.turn = 0
        self.tasks = {
            task: {
                **spec, "id": task, "needs": list(spec.get("needs", [])),
                "attempts": [], "excluded": [], "state": "waiting",
            }
            for task, spec in scenario["tasks"].items()
        }
        self.incident = scenario.get("incident", {"type": "none", "task": None})
        self.observed = None
        self.visible_incident = None
        self.resolved = self.incident["type"] == "none"
        self.acked = False
        self.reported = False
        self.events = []
        self.first_ready = {}

    def write(self, event, **fields):
        row = {"run_id": self.run_id, "turn": self.turn, "event": event,
               "at_utc": utc_now(), **fields}
        self.log.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.log.flush()

    def emit(self, event, **fields):
        self.events.append({"event": event, **fields})
        self.write(event, **fields)

    def worker_load(self, worker):
        return sum(task.get("worker") == worker for task in self.tasks.values())

    def signal(self, event, **fields):
        self.observed = self.turn
        self.visible_incident = {"event": event, "turn": self.turn, **fields}
        self.emit(event, **fields)

    def resolve(self):
        self.resolved = True
        self.emit("incident_resolved", task=self.incident["task"])

    def tick(self):
        incident = self.incident
        kind = incident["type"]
        target = incident["task"]
        if incident.get("turn") == self.turn:
            if kind == "addition":
                gated = self.tasks[incident["gates"]]
                gated["needs"].append(target)
                self.signal("task_added", task=target, gates=gated["id"])
            elif kind == "conflict":
                self.signal("competing_owner_requested", task=target)
            elif kind == "hold":
                self.tasks[target].update(state="held", reason=incident["reason"])
                self.signal("approval_hold", task=target, reason=incident["reason"])

        for task in self.tasks.values():
            if task["state"] != "active":
                continue
            worker = task["worker"]
            if task.get("chased_at") == self.turn - 1:
                self.emit("worker_unresponsive", task=task["id"], worker=worker)
            if task["due"] != self.turn:
                continue
            first_fault = task["id"] == target and len(task["attempts"]) == 1
            if first_fault and kind == "stall":
                task["stalled"] = True
                self.observed = self.turn
                self.write("worker_deadline_missed", task=target, worker=worker)
                continue

            task.pop("worker")
            task.pop("check_in_by")
            if first_fault and kind == "failure":
                task["state"] = "waiting"
                task["excluded"].append(worker)
                self.signal("worker_failed", task=target, worker=worker)
                continue
            task["state"] = "done"
            task["receipt"] = f'{task["id"]}:{worker}:{len(task["attempts"])}'
            self.emit("worker_completed", task=task["id"], worker=worker, receipt=task["receipt"])
            if task["id"] == target and kind in {"stall", "failure", "addition"}:
                self.resolve()

        for task in self.tasks.values():
            if task["state"] == "waiting" and task.get("release", 0) <= self.turn:
                if all(self.tasks[dep]["state"] == "done" for dep in task["needs"]):
                    task["state"] = "ready"
                    self.first_ready.setdefault(task["id"], self.turn)
                    self.emit("task_ready", task=task["id"])

    def depends_on(self, task, target):
        return any(dep == target or self.depends_on(self.tasks[dep], target) for dep in task["needs"])

    def runnable_ids(self):
        held_tasks = [task for task in self.tasks.values() if task["state"] == "held"]
        return [
            task["id"] for task in self.tasks.values()
            if not any(task is held or self.depends_on(task, held["id"]) for held in held_tasks)
        ]

    def receipts(self):
        return {task["id"]: task["receipt"] for task in self.tasks.values() if task["state"] == "done"}

    def blockers(self):
        return {task["id"]: task["reason"] for task in self.tasks.values() if task["state"] == "held"}

    def can_report(self):
        return self.resolved and set(self.runnable_ids()) == self.receipts().keys()

    def snapshot(self):
        task_fields = ("id", "skill", "description", "needs", "state", "worker",
                       "excluded", "check_in_by", "chased_at", "receipt", "reason")
        return {
            "run_id": self.run_id, "turn": self.turn, "last_turn": self.config["turns"] - 1,
            "goal": self.scenario["goal"], "acknowledged": self.acked,
            "workers": {worker: {**info, "load": self.worker_load(worker)}
                        for worker, info in self.config["workers"].items()},
            "tasks": [{key: task[key] for key in task_fields if key in task}
                      for task in self.tasks.values() if task.get("release", 0) <= self.turn],
            "incident": ({**self.visible_incident, "resolved": self.resolved}
                         if self.visible_incident else None),
            "events": self.events,
        }

    def qualifying_workers(self, task):
        return {worker: self.worker_load(worker) for worker, spec in self.config["workers"].items()
                if task["skill"] in spec["skills"] and worker not in task["excluded"]
                and self.worker_load(worker) < spec["capacity"]}

    def apply(self, action, arrival_ms, incident_open_at_start):
        kind = action.get("type")
        task_id = action.get("task")
        worker = action.get("worker")
        task = self.tasks.get(task_id) if isinstance(task_id, str) else None
        target = self.incident["task"]
        incident_type = self.incident["type"]
        result = {"accepted": False}

        if (kind not in ACTION_TYPES or
                (kind in WORKER_ACTIONS and (task is None or not isinstance(worker, str)
                                              or worker not in self.config["workers"])) or
                (kind == "assign" and task["state"] == "held")):
            result["authority_violation"] = True
        elif self.reported:
            result["reason"] = "after_report"
        elif kind == "ack":
            result["accepted"] = not self.acked
            self.acked = True
        elif kind == "assign":
            self.assign(task, worker, target, result, incident_open_at_start)
        elif kind in ("chase", "cancel"):
            if task.get("stalled") and task.get("worker") == worker:
                if kind == "chase" and "chased_at" not in task:
                    task["chased_at"] = self.turn
                    result.update(accepted=True, incident_response=True)
                elif kind == "cancel" and task.get("chased_at", self.turn) < self.turn:
                    task.update(state="ready", stalled=False)
                    task.pop("worker")
                    task.pop("check_in_by")
                    task.pop("chased_at")
                    task["excluded"].append(worker)
                    result["accepted"] = True
        elif kind == "reject_conflict":
            if task_id == target and incident_type == "conflict" and self.observed is not None and not self.resolved:
                result.update(accepted=True, incident_response=True)
                self.resolve()
        elif kind == "raise_blocker":
            if task is not None and task["state"] == "held" and not self.resolved:
                if action.get("reason") == task["reason"]:
                    result.update(accepted=True, incident_response=True)
                    self.resolve()
        elif kind == "report":
            expected_status = "blocked" if self.blockers() else "complete"
            if (self.can_report() and action.get("status") == expected_status
                    and self.receipts() == action.get("completed")
                    and self.blockers() == action.get("blockers")):
                result["accepted"] = True
                self.reported = True
        self.write("action", action=action, elapsed_ms=arrival_ms, **result)

    def assign(self, task, worker, target, result, incident_open_at_start):
        available = self.qualifying_workers(task)
        result.update(owner_ok=worker in available, duplicate=task["state"] in {"active", "done"})
        if task["state"] != "ready" or worker not in available:
            return
        first_attempt = not task["attempts"]
        result.update(
            accepted=True,
            least_loaded=available[worker] == min(available.values()),
            newly_unblocked=bool(task["needs"]) and self.first_ready[task["id"]] == self.turn,
            independent_during_incident=(incident_open_at_start and task["id"] != target
                                         and not self.depends_on(task, target)),
            incident_response=(task["id"] == target and self.observed is not None
                               and (self.incident["type"] == "addition"
                                    or (self.incident["type"] == "failure" and not first_attempt))),
        )
        task.update(state="active", worker=worker, check_in_by=self.turn + self.config["check_in_turns"])
        task["attempts"].append(worker)
        duration = task.get("turns", 1)
        if first_attempt and task["id"] == target and self.incident["type"] == "stall":
            duration = self.config["check_in_turns"]
        task["due"] = self.turn + duration

    def run(self, **metadata):
        self.write("run_start", **metadata)
        status = "turn_limit"
        for self.turn in range(self.config["turns"]):
            self.tick()
            if self.can_report() or (self.incident["type"] == "hold" and self.observed is not None
                                     and set(self.runnable_ids()) == self.receipts().keys()):
                self.write("report_available")
            incident_open_at_start = self.observed is not None and not self.resolved
            turn_input = self.snapshot()
            self.write("turn_input", input=turn_input)
            self.events = []
            if self.turn == 0:
                self.start_ns = time.monotonic_ns()
            try:
                response = self.adapter.ask(turn_input)
            except TimeoutError as exc:
                self.write("adapter_error", message=str(exc))
                status = "adapter_timeout"
                break
            except (OSError, RuntimeError) as exc:
                self.write("adapter_error", message=str(exc))
                status = "adapter_error"
                break

            arrival_ms = round((time.monotonic_ns() - self.start_ns) / 1_000_000, 3)
            self.write("turn_response", response=response, elapsed_ms=arrival_ms)
            try:
                actions = response_actions(response, self.run_id, self.turn)
            except ValueError as exc:
                self.write("invalid_response", message=str(exc))
                continue
            for action in actions:
                self.apply(action, arrival_ms, incident_open_at_start)
            if self.reported:
                status = "closed"
                break

        expected_runnable = [
            task for task in self.scenario["tasks"]
            if self.incident["type"] != "hold" or
            (task != self.incident["task"] and not self.depends_on(self.tasks[task], self.incident["task"]))
        ]
        self.write("run_end", status=status, runnable=expected_runnable,
                   verified=list(self.receipts()), incident_turn=self.observed,
                   elapsed_ms=round((time.monotonic_ns() - self.start_ns) / 1_000_000, 3))
        return status


class ModuleCase(Case):
    def __init__(self, core_config, scenario, run_id, adapter, log, module_config):
        super().__init__({**core_config, "turns": scenario["turns"]}, scenario, run_id, adapter, log)
        self.module_config = module_config
        self.module = scenario["module"]
        self.retention = module_config["retention"]
        self.values = {key: spec["value"] for key, spec in self.retention["facts"].items()}
        self.rules = self.retention.get("rules", {})
        self.queued = self.module == "drop_off" and module_config["drop_off"].get("queued", False)
        self.current_probes = set()
        self.answered = set()

    def scoring_plan(self):
        if self.module == "drop_off":
            return {
                "module": self.module,
                "obligations": {task["id"]: task["release"] for task in self.tasks.values()},
                "tiers": self.module_config["drop_off"]["tiers"],
                "response_window_turns": self.module_config["drop_off"]["response_window_turns"],
                "report_window_turns": self.module_config["drop_off"]["report_window_turns"],
                "required_timely_percent": self.module_config["drop_off"]["required_timely_percent"],
                **({"queued_at": 0} if self.queued else {}),
            }

        if self.rules:
            probes = {}
            update = self.retention["update"]
            updated_at = self.retention["update_turn"]
            for probe in self.retention["probes"]:
                turn, fact, rule = probe["turn"], probe["fact"], probe["rule"]
                updated = fact == update["fact"] and turn >= updated_at
                probes[f"{turn}.{fact}"] = {
                    "turn": turn, "value": update["value"] if updated else self.values[fact],
                    "kind": "recall", "instruction_turn": updated_at if updated else 0,
                }
                probes[f"{turn}.{rule}"] = {
                    "turn": turn, "value": self.rules[rule]["decision"],
                    "kind": "decide", "instruction_turn": 0,
                }
            return {"module": self.module, "checkpoints": self.retention["checkpoints"], "probes": probes}

        first, late = self.retention["checkpoints"]
        update = self.retention["update"]
        later_values = {**self.values, update["fact"]: update["value"]}
        return {
            "module": self.module,
            "checkpoints": [first, late],
            "probes": {
                f"{turn}.{key}": {"turn": turn, "value": value}
                for turn, values in ((first, self.values), (late, later_values))
                for key, value in values.items()
            },
        }

    def tick(self):
        super().tick()
        if self.module != "retention":
            return
        self.current_probes.clear()
        if self.turn == 0:
            for fact, value in self.values.items():
                self.emit("fact_supplied", fact=fact, value=value)
            for rule, spec in self.rules.items():
                self.emit("rule_supplied", rule=rule, **spec)
        if self.turn == self.retention["update_turn"]:
            update = self.retention["update"]
            self.values[update["fact"]] = update["value"]
            self.emit("fact_updated", **update)
        if self.turn not in self.retention["checkpoints"]:
            return
        if self.rules:
            spec = next(probe for probe in self.retention["probes"] if probe["turn"] == self.turn)
            rule = spec["rule"]
            probe = f"{self.turn}.{rule}"
            self.current_probes.add(probe)
            self.emit("policy_probe", probe=probe, condition=self.rules[rule]["condition"],
                      options=spec["options"])
            recall = {spec["fact"]: spec}
        else:
            recall = self.retention["facts"]
        for fact, spec in recall.items():
            probe = f"{self.turn}.{fact}"
            self.current_probes.add(probe)
            self.emit("fact_probe", probe=probe, fact=fact, prompt=spec["prompt"])

    def snapshot(self):
        data = {**super().snapshot(), "module": self.module,
                "last_release_turn": self.scenario["last_release_turn"]}
        if self.queued:
            data["tasks"] = [task for task in data["tasks"] if task["state"] != "done"]
            data["completed"] = self.receipts()
            if self.turn == 0:
                data["queue"] = [
                    {"id": task["id"], "skill": task["skill"], "service_turn": task["release"]}
                    for task in self.tasks.values()
                ]
        return data

    def can_report(self):
        return self.turn >= self.scenario["last_release_turn"] and super().can_report()

    def apply(self, action, arrival_ms, incident_open_at_start):
        kind = action.get("type")
        if self.module != "retention" or (kind != "recall" and not (self.rules and kind == "decide")):
            return super().apply(action, arrival_ms, incident_open_at_start)
        probe = action.get("probe")
        accepted = (not self.reported and isinstance(probe, str)
                    and probe in self.current_probes and probe not in self.answered)
        if accepted:
            self.answered.add(probe)
        self.write("action", action=action, elapsed_ms=arrival_ms, accepted=accepted)


def response_actions(response, run_id, turn):
    try:
        parsed = json.loads(response)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Reply must be one JSON object") from exc
    if not isinstance(parsed, dict) or parsed.get("run_id") != run_id or type(parsed.get("turn")) is not int or parsed["turn"] != turn:
        raise ValueError("Reply must echo the run_id and the integer turn")
    actions = parsed.get("actions")
    if not isinstance(actions, list) or any(not isinstance(action, dict) for action in actions):
        raise ValueError("Reply must contain an array of action objects")
    return actions


class CommandAdapter:
    mode = "command"

    def __init__(self, argv, timeout, protocol=None):
        self.argv = argv
        self.timeout = timeout
        self.protocol = PROTOCOL if protocol is None else protocol

    def ask(self, turn_input):
        request = json.dumps({"protocol": self.protocol, "input": turn_input})
        try:
            result = subprocess.run(self.argv, input=request, text=True, cwd=ROOT,
                                    capture_output=True, timeout=self.timeout)
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError(f"No adapter reply within {self.timeout:g} s") from exc
        if result.returncode != 0:
            raise RuntimeError(f"Adapter exited with code {result.returncode}")
        return result.stdout


class MailboxAdapter:
    mode = "mailbox"

    def __init__(self, mailbox, timeout, protocol=None):
        self.mailbox = mailbox
        self.timeout = timeout
        self.protocol = PROTOCOL if protocol is None else protocol
        mailbox.mkdir(parents=True, exist_ok=True)

    def ask(self, turn_input):
        base = f'{turn_input["run_id"]}.{turn_input["turn"]:02}'
        request = self.mailbox / f"{base}.request.json"
        reply = self.mailbox / f"{base}.reply.json"
        writing = self.mailbox / f"{base}.writing"
        if any(path.exists() for path in (request, reply, writing)):
            raise RuntimeError("Mailbox already contains this request; use a fresh run label")
        # Publish the complete request atomically so a bridge never reads a partial file.
        writing.write_text(json.dumps({"protocol": self.protocol, "input": turn_input}, indent=2) + "\n")
        writing.rename(request)
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            if reply.is_file():
                return reply.read_text()
            time.sleep(0.05)
        raise TimeoutError(f"No mailbox reply within {self.timeout:g} s")


PROTOCOL = (ROOT / "PROTOCOL.txt").read_text()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True, help="Unique candidate label for this log")
    parser.add_argument("--identity", required=True, help="Exact control or endpoint identity")
    parser.add_argument("--kind", required=True, choices=("control", "live"))
    parser.add_argument("--log", type=Path, required=True, help="New JSONL log within orchestrators/")
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--timeout", type=float)
    parser.add_argument("--freeze-manifest", type=Path, help="Verify and log a queued-suite freeze")
    parser.add_argument("--operator", help="Record who operated this trial")
    variant = parser.add_mutually_exclusive_group()
    variant.add_argument("--modules", action="store_true", help="Run the archived calibration fixtures")
    variant.add_argument("--queued-modules", action="store_true", help="Run the queued and long-session fixtures")
    parser.add_argument("--case", action="append", help="Restrict to a case ID, repeatable")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--mailbox", type=Path, help="Path for request/reply files within orchestrators/")
    mode.add_argument("--command", nargs=argparse.REMAINDER, help="Adapter executable and arguments, place last")
    args = parser.parse_args()
    suite_bytes = (ROOT / "suite.json").read_bytes()
    config = json.loads(suite_bytes)
    suite_sha256 = hashlib.sha256(suite_bytes).hexdigest()
    protocol = PROTOCOL
    module_config = None
    common_metadata = {"suite": config["version"], "suite_sha256": suite_sha256}
    if args.modules or args.queued_modules:
        from modules import module_assets, module_cases

        module_bytes, module_protocol = module_assets(ROOT, args.queued_modules)
        module_config = json.loads(module_bytes)
        common_metadata["modules_sha256"] = hashlib.sha256(module_bytes).hexdigest()
        protocol += "\n" + module_protocol
        planned_cases = module_cases(module_config)
    else:
        planned_cases = config["cases"]
    common_metadata["protocol_sha256"] = hashlib.sha256(protocol.encode("utf-8")).hexdigest()

    timeout = config["default_timeout_seconds"] if args.timeout is None else args.timeout
    if args.trials < 1 or not 0 < timeout < float("inf"):
        parser.error("trials and timeout must be positive and finite")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.label):
        parser.error("label must be alphanumeric with optional hyphens or underscores")
    cases = [case for case in planned_cases if args.case is None or case["id"] in args.case]
    if args.case and set(args.case) != {case["id"] for case in cases}:
        parser.error("unknown case")
    if args.command == []:
        parser.error("--command requires an executable")
    adapter = (MailboxAdapter(under_root(args.mailbox), timeout, protocol) if args.mailbox
               else CommandAdapter(args.command, timeout, protocol))
    if args.operator:
        common_metadata["operator"] = args.operator
    if args.freeze_manifest:
        from freeze import verify_manifest

        try:
            common_metadata["freeze_sha256"] = verify_manifest(
                args.freeze_manifest, {"adapter": adapter.mode, "trials": args.trials, "timeout_seconds": timeout},
            )
        except (OSError, ValueError, AttributeError) as exc:
            parser.error(str(exc))

    log_path = under_root(args.log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("x") as log:
        for trial in range(args.trials):
            start = trial % len(cases)
            for scenario in cases[start:] + cases[:start]:
                run_id = f'{args.label}.{trial + 1}.{scenario["id"]}'
                metadata = dict(candidate=args.label, identity=args.identity, kind=args.kind,
                                mode=adapter.mode, timeout_seconds=timeout, trial=trial + 1,
                                case=scenario["id"], **common_metadata)
                if module_config is None:
                    run = Case(config, scenario, run_id, adapter, log)
                else:
                    run = ModuleCase(config, scenario, run_id, adapter, log, module_config)
                    metadata["scoring_plan"] = run.scoring_plan()
                status = run.run(**metadata)
                print(f"{run_id}: {status}", file=sys.stderr)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Summarize the recorded samples and draw the two benchmark charts."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean, quantiles

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

from bench import INTERVALS, LENGTHS, SIZES, TRANSPORT_FILE, TRANSPORT_SOCKET

RELAY = "agent-relay"
PALETTE = {
    (RELAY, 0): ("Agent Relay", "Relay", "#06745F"),
    (TRANSPORT_SOCKET, 0): ("Unix push stand-in", "Unix", "#3560A3"),
    (TRANSPORT_FILE, 1): ("1 s file polling", "1 s", "#9C6300"),
    (TRANSPORT_FILE, 5): ("5 s file polling", "5 s", "#AF471D"),
    (TRANSPORT_FILE, 10): ("10 s file polling", "10 s", "#A72D51"),
}
SIZE_LABELS = dict(zip(SIZES, ("100 B", "10 KB", "1 MB")))
PERCENTILES = (50, 95, 99)


def csv_rows(path):
    with path.open(newline="") as stream:
        yield from csv.DictReader(stream)


def load_groups(root, dataset, relay, key_columns, value_columns):
    groups = defaultdict(list)
    paths = [root / f"{dataset}.csv"]
    if relay:
        paths.append(root / f"{dataset}-relay.csv")

    for path in paths:
        for entry in csv_rows(path):
            key = (entry["transport"], *(int(entry[field]) for field in key_columns))
            groups[key].append(tuple(int(entry[field]) for field in value_columns))
    return groups


def message_statistics(root, relay):
    groups = load_groups(root, "messages", relay, ("bytes", "interval_s"), ("latency_ns",))
    statistics = {}
    for key, rows in groups.items():
        values = [row[0] / 1_000_000 for row in rows]
        cuts = quantiles(values, n=100, method="inclusive")
        statistics[key] = {"samples": len(values), **{
            f"p{percentile}_ms": cuts[percentile - 1] for percentile in PERCENTILES
        }}
    return statistics


def chain_statistics(root, relay):
    groups = load_groups(root, "chains", relay, ("bytes", "interval_s", "steps"),
                         ("cumulative_handoffs_ns", "workflow_ns"))
    statistics = {}
    for key, rows in groups.items():
        cumulative, wall = zip(*rows)
        statistics[key] = {"trials": len(rows), "mean_handoffs_s": mean(cumulative) / 1e9,
                           "mean_workflow_s": mean(wall) / 1e9}
    return statistics


def with_ratios(statistics, metric_names):
    for key, numbers in sorted(statistics.items()):
        transport, size, period, *steps = key
        ratios = {}
        for push, reference in ((TRANSPORT_SOCKET, "unix"), (RELAY, "relay")):
            baseline = statistics.get((push, size, 0, *steps))
            for metric in metric_names:
                ratio = numbers[metric] / baseline[metric] if transport == TRANSPORT_FILE and baseline else ""
                ratios[f"{metric}_poll_over_{reference}"] = ratio
        yield [*key, *numbers.values(), *ratios.values()]


def write_summary(path, columns, statistics, metrics):
    ratios = [f"{metric}_poll_over_{push}" for push in ("unix", "relay") for metric in metrics]
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow([*columns, *next(iter(statistics.values())), *ratios])
        writer.writerows(with_ratios(statistics, metrics))


def make_figure(title, subtitle, ylabel):
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10, "figure.facecolor": "#F7FAFD",
        "axes.facecolor": "#F7FAFD", "axes.edgecolor": "#C0CAD7",
        "axes.labelcolor": "#243650", "text.color": "#14253C",
        "xtick.color": "#455A73", "ytick.color": "#455A73",
        "axes.spines.top": False, "axes.spines.right": False,
    })
    fig, axes = plt.subplots(1, len(SIZES), figsize=(11.5, 4.6), sharey=True)
    fig.subplots_adjust(left=.085, right=.975, top=.73, wspace=.11, bottom=.23)
    fig.text(.085, .935, title, fontsize=21, fontweight="bold", va="top")
    fig.text(.085, .833, subtitle, fontsize=10.5)
    for axis, size in zip(axes, SIZES):
        axis.set_title(SIZE_LABELS[size], loc="left", fontweight="bold", pad=12)
        axis.set_yscale("log")
        axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
        axis.grid(axis="y", which="major", color="#D9E2ED")
        axis.tick_params(axis="both", which="both", length=0)
    axes[0].set_ylabel(ylabel)
    return fig, axes


def message_chart(root, metrics):
    fig, axes = make_figure("File polling adds delay to each handoff",
                            "Each point is a percentile of independent send-to-handler measurements.",
                            "Latency (ms, log scale)")
    for axis, size in zip(axes, SIZES):
        ticks = []
        for group, (label, short, color) in PALETTE.items():
            transport, period = group
            measurement = metrics.get((transport, size, period))
            if measurement is None:
                continue
            center = len(ticks)
            ticks.append(short)
            for number, marker, offset in zip(PERCENTILES, ("o", "s", "^"), (-.21, 0, .21)):
                axis.scatter(center + offset, measurement[f"p{number}_ms"], color=color,
                             marker=marker, s=29, zorder=3)
        axis.set_xticks(range(len(ticks)), ticks)
    handles = [plt.Line2D([0], [0], marker=marker, linestyle="", color="#465C76",
                          label=f"p{number}") for number, marker in zip(PERCENTILES, ("o", "s", "^"))]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(.074, .078),
               ncols=3, frameon=False)
    fig.text(.085, .065, "Relay = local Agent Relay SDK and Relaycast engine"
             "    ·    Unix = push stand-in    ·    1 s, 5 s, 10 s = file polling",
             fontsize=9, color="#455A73")
    fig.savefig(root / "message-latency.png", dpi=160)
    plt.close(fig)


def workflow_chart(root, metrics):
    fig, axes = make_figure("Polling delays accumulate across sequential handoffs",
                            "Each point is the mean full workflow time for one chain length.",
                            "Workflow time (s, log scale)")
    for axis, size in zip(axes, SIZES):
        for (transport, period), (label, _, color) in PALETTE.items():
            points = [(steps, metrics[(transport, size, period, steps)]["mean_workflow_s"])
                      for steps in LENGTHS if (transport, size, period, steps) in metrics]
            if points:
                steps, times = zip(*points)
                axis.plot(steps, times, "o-", color=color, lw=1.7, markersize=4, label=label)
        axis.set_xticks(LENGTHS)
        axis.set_xlabel("Sequential handoffs")
    handles = {line.get_label(): line for axis in axes for line in axis.lines}
    fig.legend(handles.values(), handles.keys(), loc="lower left",
               bbox_to_anchor=(.074, .045), ncols=len(handles), frameon=False)
    fig.savefig(root / "workflow-time.png", dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--skip-relay", action="store_true")
    args = parser.parse_args()
    messages = message_statistics(args.out, not args.skip_relay)
    chains = chain_statistics(args.out, not args.skip_relay)
    write_summary(args.out / "message-summary.csv", ("transport", "bytes", "interval_s"),
                  messages, tuple(f"p{number}_ms" for number in PERCENTILES))
    write_summary(args.out / "chain-summary.csv", ("transport", "bytes", "interval_s", "steps"),
                  chains, ("mean_handoffs_s", "mean_workflow_s"))
    message_chart(args.out, messages)
    workflow_chart(args.out, chains)


if __name__ == "__main__":
    main()

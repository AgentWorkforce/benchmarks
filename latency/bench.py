#!/usr/bin/env python3
"""Measure agent handoffs on a single host with a shared monotonic clock."""

import argparse
import asyncio
import csv
import hashlib
import json
import os
import platform
import random
import shutil
import struct
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

SIZES = (100, 10_000, 1_000_000)
INTERVALS = (1, 5, 10)
LENGTHS = (10, 50, 100)
SEED = 20261130
WORK_SECONDS = 0.005
PAYLOADS = {size: random.Random(SEED + size).randbytes(size) for size in SIZES}
DIGESTS = {size: hashlib.sha256(data).digest() for size, data in PAYLOADS.items()}
TRANSPORT_FILE = "file-poll"
TRANSPORT_SOCKET = "unix-push-stand-in"
HEADER = struct.Struct("!IQ")


def now():
    return time.monotonic_ns()


def acted(data, size):
    if len(data) != size or hashlib.sha256(data).digest() != DIGESTS[size]:
        raise ValueError("receiver observed an incomplete or altered message")
    return now()


async def sleep_until(deadline):
    await asyncio.sleep(max(0, deadline - asyncio.get_running_loop().time()))


def publish_file(path, data):
    staging = path.with_suffix(".pending")
    started = now()
    staging.write_bytes(data)
    staging.replace(path)
    return started


async def poll_file(path, size, epoch, phase, interval):
    loop = asyncio.get_running_loop()
    cursor = epoch + phase
    while True:
        await sleep_until(cursor)
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            cursor += interval
            if cursor < loop.time():
                cursor += (int((loop.time() - cursor) / interval) + 1) * interval
        else:
            received = acted(data, size)
            path.unlink()
            return received


async def file_message(path, size, epoch, offset, phase, interval):
    receiver = asyncio.create_task(poll_file(path, size, epoch, phase, interval))
    await sleep_until(epoch + offset)
    sent = publish_file(path, PAYLOADS[size])
    return await receiver - sent


class UnixPush:
    """Two persistent streams through a broker that forwards complete frames."""

    def __init__(self, path):
        self.path = path
        self.peers = asyncio.Queue()

    async def _accept(self, reader, writer):
        self.peers.put_nowait((reader, writer))

    async def __aenter__(self):
        self.server = await asyncio.start_unix_server(self._accept, self.path)
        _, self.sender = await asyncio.open_unix_connection(self.path)
        broker_reader, self.ingress = await self.peers.get()
        self.receiver, self.egress = await asyncio.open_unix_connection(self.path)
        _, broker_writer = await self.peers.get()
        self.broker_writer = broker_writer
        self.broker = asyncio.create_task(self._forward(broker_reader, broker_writer))
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        self.server.close()
        self.broker.cancel()
        await asyncio.gather(self.broker, return_exceptions=True)
        for writer in (self.sender, self.ingress, self.egress, self.broker_writer):
            writer.close()
        await asyncio.gather(*(writer.wait_closed() for writer in (
            self.sender, self.ingress, self.egress, self.broker_writer)))
        await self.server.wait_closed()
        self.path.unlink(missing_ok=True)

    async def _forward(self, reader, writer):
        while True:
            header = await reader.readexactly(HEADER.size)
            size, _ = HEADER.unpack(header)
            data = await reader.readexactly(size)
            writer.write(header)
            writer.write(data)
            await writer.drain()

    async def send(self, size):
        data = PAYLOADS[size]
        started = now()
        self.sender.write(HEADER.pack(size, started))
        self.sender.write(data)
        await self.sender.drain()
        return started

    async def receive(self, size):
        header = await self.receiver.readexactly(HEADER.size)
        frame_size, started = HEADER.unpack(header)
        if frame_size != size:
            raise ValueError("unexpected frame size")
        received = acted(await self.receiver.readexactly(size), size)
        return started, received


def write_csv(path, columns, rows):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(columns.split(","))
        writer.writerows(rows)


async def socket_messages(transport, samples):
    for size in SIZES:
        for _ in range(10):
            await transport.send(size)
            await transport.receive(size)
        for sample in range(1, samples + 1):
            started = await transport.send(size)
            observed_start, received = await transport.receive(size)
            if observed_start != started:
                raise ValueError("push frame arrived out of order")
            yield (TRANSPORT_SOCKET, size, 0, sample, received - started)


async def collect_file_messages(root, epoch, samples, completed):
    async def cell(size, interval):
        folder = root / f"messages-{size}-{interval}"
        folder.mkdir()
        rng = random.Random(f"{SEED}/messages/{interval}")
        jobs = []
        for sample in range(1, samples + 1):
            phase = rng.uniform(0, interval)
            offset = rng.uniform(0, 4 * interval)
            path = folder / f"{sample:04}.msg"
            jobs.append(file_message(path, size, epoch, offset, phase, interval))
        times = await asyncio.gather(*jobs)
        return [(TRANSPORT_FILE, size, interval, i, value)
                for i, value in enumerate(times, 1)]

    results = await asyncio.gather(*(cell(size, period)
                                    for size in SIZES for period in INTERVALS))
    rows = [row for cell_rows in results for row in cell_rows]
    print("Polling message matrix complete", flush=True)
    completed.set()
    return rows


async def chain(length, send, receive):
    elapsed = []
    launch = now()
    for stage in range(length):
        sent = await send(stage)
        received = await receive(stage, sent)
        elapsed.append(received - sent)
        await asyncio.sleep(WORK_SECONDS)
    return elapsed, now() - launch


async def file_chain(root, epoch, size, interval, length, trial):
    folder = root / f"chain-{size}-{interval}-{length}-{trial}"
    folder.mkdir()
    paths = [folder / f"{stage:03}.msg" for stage in range(length)]
    rng = random.Random(f"{SEED}/chain/{interval}/{length}/{trial}")
    phases = [rng.uniform(0, interval) for _ in paths]
    receivers = [asyncio.create_task(poll_file(path, size, epoch, phase, interval))
                 for path, phase in zip(paths, phases)]

    async def send(stage):
        return publish_file(paths[stage], PAYLOADS[size])

    async def receive(stage, _sent):
        return await receivers[stage]

    # Run the polling clocks for a whole interval before the first send.
    await sleep_until(epoch + interval + rng.uniform(0, interval))
    hops, workflow = await chain(length, send, receive)
    print(f"Polling chain complete: {size} B, {interval}s, {length} steps, run {trial}",
          flush=True)
    return (TRANSPORT_FILE, size, interval, length, trial, hops, workflow)


async def socket_chains(transport, trials):
    rows = []
    for size in SIZES:
        async def send(_stage):
            return await transport.send(size)

        async def receive(_stage, sent):
            observed_start, received = await transport.receive(size)
            if observed_start != sent:
                raise ValueError("push frame arrived out of order")
            return received

        for length in LENGTHS:
            for trial in range(1, trials + 1):
                hops, workflow = await chain(length, send, receive)
                rows.append((TRANSPORT_SOCKET, size, 0, length, trial, hops, workflow))
    return rows


async def collect(args, root):
    measures = []
    chains = []
    if args.transport in ("all", "push"):
        # Unix-socket paths are byte-limited. Bind relative to the benchmark directory.
        socket_path = root.relative_to(Path.cwd()) / "push.sock"
        async with UnixPush(socket_path) as transport:
            measures.extend([row async for row in socket_messages(transport, args.messages)])
            chains.extend(await socket_chains(transport, args.trials))
        print("Unix push stand-in matrix complete", flush=True)

    if args.transport in ("all", "poll"):
        epoch = asyncio.get_running_loop().time() + 2
        completed = asyncio.Event()

        async def collect_chains():
            await completed.wait()
            chain_epoch = asyncio.get_running_loop().time() + 3
            return await asyncio.gather(
                *(file_chain(root, chain_epoch, size, period, length, trial)
                  for size in SIZES for period in INTERVALS for length in LENGTHS
                  for trial in range(1, args.trials + 1))
            )

        poll_measures, poll_chains = await asyncio.gather(
            collect_file_messages(root, epoch, args.messages, completed), collect_chains())
        measures.extend(poll_measures)
        chains.extend(poll_chains)
    return measures, chains


def machine():
    cpu = Path("/proc/cpuinfo")
    cpu_model = next((line.split(":", 1)[1].strip() for line in cpu.read_text().splitlines()
                      if line.startswith("model name")), platform.processor()) if cpu.exists() else platform.processor()
    filesystem = subprocess.check_output(["stat", "-f", "-c", "%T", "."], text=True).strip()
    return {"os": platform.system(), "kernel": platform.release(), "cpu": cpu_model,
            "logical_cpus": os.cpu_count(), "filesystem": filesystem,
            "python": platform.python_version()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--transport", choices=("all", "push", "poll"), default="all")
    parser.add_argument("--messages", type=int, default=200)
    parser.add_argument("--trials", type=int, default=5)
    args = parser.parse_args()
    if args.messages < 1 or args.trials < 1:
        parser.error("sample and trial counts must be positive")

    root = Path.cwd() / ".bench-work" / f"run-{os.getpid()}"
    root.mkdir(parents=True)
    started = datetime.now(timezone.utc)
    try:
        messages, chains = asyncio.run(collect(args, root))
    finally:
        shutil.rmtree(root)

    args.out.mkdir(parents=True, exist_ok=True)
    suffix = f"-{args.transport}" if args.transport != "all" else ""
    write_csv(args.out / f"messages{suffix}.csv", "transport,bytes,interval_s,sample,latency_ns",
              sorted(messages))
    write_csv(args.out / f"chains{suffix}.csv",
              "transport,bytes,interval_s,steps,trial,cumulative_handoffs_ns,workflow_ns",
              [(*row[:5], sum(row[5]), row[6]) for row in sorted(chains)])
    write_csv(args.out / f"handoffs{suffix}.csv",
              "transport,bytes,interval_s,steps,trial,step,latency_ns",
              [(*row[:5], index, value) for row in sorted(chains)
               for index, value in enumerate(row[5], 1)])
    metadata = {**machine(), "started_utc": started.isoformat(),
                "completed_utc": datetime.now(timezone.utc).isoformat(),
                "messages_per_cell": args.messages, "trials_per_cell": args.trials,
                "seed": SEED, "work_seconds_per_stage": WORK_SECONDS,
                "transport": args.transport}
    (args.out / f"environment{suffix}.json").write_text(json.dumps(metadata, indent=2) + "\n")


if __name__ == "__main__":
    main()

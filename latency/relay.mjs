#!/usr/bin/env node
import assert from "node:assert/strict";
import { fork } from "node:child_process";
import { createHash } from "node:crypto";
import { once } from "node:events";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { readFileSync } from "node:fs";
import { setTimeout as sleep } from "node:timers/promises";
import { parseArgs } from "node:util";
import {
  createAgentClient, createWorkspace, createWorkspaceClient,
} from "@agent-relay/sdk/messaging";

const SIZES = [100, 10_000, 1_000_000];
const LENGTHS = [10, 50, 100];
const WORK_MS = 5;
const TRANSPORT = "agent-relay";
const now = process.hrtime.bigint;
const digest = (text) => createHash("sha256").update(text, "utf8").digest("hex");
const SHARED_TEXT = createHash("shake256", { outputLength: 750_000 })
  .update("Agent Workforce benchmark 20261130").digest("base64");
const { values } = parseArgs({
  options: {
    out: { type: "string", default: "results" },
    messages: { type: "string", default: "200" },
    trials: { type: "string", default: "5" },
  },
});
const samples = Number(values.messages);
const trials = Number(values.trials);
assert(Number.isSafeInteger(samples) && samples > 0, "invalid --messages");
assert(Number.isSafeInteger(trials) && trials > 0, "invalid --trials");

function timeout(promise, ms, label) {
  let timer;
  return Promise.race([
    promise,
    new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error(`${label} exceeded ${ms} ms`)), ms);
    }),
  ]).finally(() => clearTimeout(timer));
}

async function createActors(baseUrl, listeners) {
  const workspace = await createWorkspace("latency-benchmark", { baseUrl });
  const workspaceKey = workspace.apiKey ?? workspace.api_key;
  assert(workspaceKey, "workspace creation returned no key");
  const admin = createWorkspaceClient({ workspaceKey, baseUrl });
  const actors = [];
  for (let index = 0; index <= Math.max(...LENGTHS); index++) {
    const name = `bench-${index}`;
    const { token: agentToken } = await admin.agents.registerOrRotate({ name, type: "agent" });
    const client = createAgentClient({ baseUrl, agentToken, sessionRef: null });
    client.connect();
    listeners.push(client);
    const actor = { name, client, pending: null };
    client.on.dmReceived((event) => {
      const pending = actor.pending;
      const text = event.message?.text;
      if (!pending || !text?.startsWith(pending.prefix)) return;
      if (Buffer.byteLength(text) !== pending.size || digest(text) !== pending.hash) {
        pending.reject(new Error("receiver observed an incomplete or altered message"));
        return;
      }
      pending.resolve(now());
    });
    const connected = new Promise((resolve) => client.on.connected(resolve));
    await timeout(connected, 10_000, `WebSocket for ${name}`);
    actors.push(actor);
  }
  return actors;
}

let sequence = 0;
async function deliver(from, to, size) {
  const prefix = `${++sequence}:`;
  const text = prefix + SHARED_TEXT.slice(0, size - prefix.length);
  const hash = digest(text);
  const received = new Promise((resolve, reject) => {
    assert(!to.pending, "receiver already has a pending message");
    to.pending = { prefix, size, hash, resolve, reject };
  });
  try {
    const sent = now();
    const [acted] = await timeout(
      Promise.all([received, from.client.dm(to.name, text)]), 15_000, "Relay DM",
    );
    return acted - sent;
  } finally {
    to.pending = null;
  }
}

function csv(out, file, header, rows) {
  return writeFile(join(out, file), `${header}\n${rows.map((row) => row.join(",")).join("\n")}\n`);
}

async function run(baseUrl, listeners) {
  const actors = await createActors(baseUrl, listeners);
  const messages = [];
  const chains = [];
  const handoffs = [];
  const started = new Date().toISOString();
  for (const size of SIZES) {
    for (let i = 0; i < 10; i++) await deliver(actors[0], actors[1], size);
    for (let i = 1; i <= samples; i++) {
      messages.push([TRANSPORT, size, 0, i, await deliver(actors[0], actors[1], size)]);
    }
    console.log(`Relay message cell complete: ${size} B (${samples} samples)`);
  }
  // Prime each adjacent pair's conversation before any timed chain run.
  for (let stage = 0; stage < LENGTHS.at(-1); stage++) {
    await deliver(actors[stage], actors[stage + 1], SIZES[0]);
  }

  for (const size of SIZES) {
    for (const length of LENGTHS) {
      for (let trial = 1; trial <= trials; trial++) {
        let cumulative = 0n;
        const launch = now();
        for (let stage = 0; stage < length; stage++) {
          const elapsed = await deliver(actors[stage], actors[stage + 1], size);
          cumulative += elapsed;
          handoffs.push([TRANSPORT, size, 0, length, trial, stage + 1, elapsed]);
          await sleep(WORK_MS);
        }
        chains.push([TRANSPORT, size, 0, length, trial, cumulative, now() - launch]);
      }
      console.log(`Relay chain cell complete: ${size} B, ${length} steps (${trials} runs)`);
    }
  }

  await mkdir(values.out, { recursive: true });
  await Promise.all([
    csv(values.out, "messages-relay.csv", "transport,bytes,interval_s,sample,latency_ns", messages),
    csv(values.out, "chains-relay.csv",
      "transport,bytes,interval_s,steps,trial,cumulative_handoffs_ns,workflow_ns", chains),
    csv(values.out, "handoffs-relay.csv",
      "transport,bytes,interval_s,steps,trial,step,latency_ns", handoffs),
    writeFile(join(values.out, "environment-relay.json"), JSON.stringify({
      started_utc: started,
      completed_utc: new Date().toISOString(),
      node: process.version,
      sqlite: "local engine, fresh database per execution",
      sdk: JSON.parse(readFileSync("node_modules/@agent-relay/sdk/package.json", "utf8")).version,
      engine: JSON.parse(readFileSync("node_modules/@relaycast/engine/package.json", "utf8")).version,
      messages_per_cell: samples,
      trials_per_cell: trials,
      work_seconds_per_stage: WORK_MS / 1000,
    }, null, 2) + "\n"),
  ]);
}

await mkdir(".bench-work", { recursive: true });
const directory = await mkdtemp(".bench-work/relay-");
const engine = fork(new URL("./relay-engine.mjs", import.meta.url), [directory], {
  env: { PATH: process.env.PATH, TMPDIR: directory },
});
const listeners = [];
const exited = once(engine, "exit");
try {
  const [port] = await timeout(Promise.race([
    once(engine, "message"),
    exited.then(([status]) => { throw new Error(`Relay engine exited during setup (${status})`); }),
  ]), 15_000, "Relay engine setup");
  await run(`http://127.0.0.1:${port}`, listeners);
} finally {
  await Promise.allSettled(listeners.map((listener) => listener.disconnect()));
  if (engine.connected) engine.disconnect();
  try {
    await timeout(exited, 10_000, "Relay engine shutdown");
  } catch {
    engine.kill();
    await exited;
  }
  await rm(directory, { recursive: true, force: true });
}

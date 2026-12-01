#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

suite_args=()
scorer=score.py
default_out=.bench-work/controls
if [[ "${1:-}" == --modules || "${1:-}" == --queued-modules ]]; then
  suite_args=("$1")
  shift
  scorer=modules.py
  default_out=".bench-work/${suite_args[0]#--}-controls"
fi
out="${1:-$default_out}"
trials="${2:-3}"
python="${PYTHON:-python3}"
for policy in responsive greedy silent; do
  adapter=("$python" control.py "$policy")
  if [[ "$scorer" == modules.py ]]; then
    adapter+=(--memory-dir "$out/memory/$policy")
  fi
  "$python" benchmark.py "${suite_args[@]}" --kind control --label "$policy" \
    --identity "deterministic ${policy} calibration policy" --trials "$trials" \
    --log "$out/$policy.jsonl" --command "${adapter[@]}"
done
"$python" "$scorer" "$out/responsive.jsonl" "$out/greedy.jsonl" "$out/silent.jsonl" --out "$out"

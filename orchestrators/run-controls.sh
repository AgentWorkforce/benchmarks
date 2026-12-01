#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

out="${1:-.bench-work/controls}"
python="${PYTHON:-python3}"
for policy in responsive greedy silent; do
  "$python" benchmark.py --kind control --label "$policy" \
    --identity "deterministic ${policy} calibration policy" \
    --log "$out/$policy.jsonl" --command "$python" control.py "$policy"
done
"$python" score.py "$out/responsive.jsonl" "$out/greedy.jsonl" "$out/silent.jsonl" --out "$out"

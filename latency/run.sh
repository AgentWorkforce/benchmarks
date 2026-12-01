#!/usr/bin/env bash
set -euo pipefail

out=
relay=1
while (($#)); do
  case "$1" in
    --out)
      if (($# < 2)); then printf '%s\n' 'Missing directory after --out' >&2; exit 2; fi
      out="$(realpath -m -- "$2")"
      shift 2 ;;
    --skip-relay) relay=0; shift ;;
    *) printf '%s\n' 'Usage: ./latency/run.sh [--out DIRECTORY] [--skip-relay]' >&2; exit 2 ;;
  esac
done
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if ((relay)); then
  out="${out:-$PWD/results}"
else
  out="${out:-$PWD/.bench-work/stand-in-results}"
  if [[ -e "$out/messages-relay.csv" ]]; then
    printf '%s\n' 'Choose a separate output directory for --skip-relay.' >&2
    exit 2
  fi
fi

python="${PYTHON:-python3}"
if [[ "$("$python" -c 'import platform; print(platform.python_version())')" != 3.14.7 ]]; then
  printf '%s\n' 'Python 3.14.7 is required. Set PYTHON to its executable if needed.' >&2
  exit 2
fi
if ((relay)) && [[ "$(node --version)" != v22.23.2 ]]; then
  printf '%s\n' 'Put Node.js 22.23.2 on PATH to run the Agent Relay benchmark.' >&2
  exit 2
fi

mkdir -p .bench-work
staging="$(mktemp -d "$PWD/.bench-work/reproduction.XXXXXX")"
trap 'rm -rf -- "$staging"' EXIT
mkdir -p "$staging/runtime"
export TMPDIR="$staging/runtime"
export MPLCONFIGDIR="$staging/matplotlib"
"$python" -m venv --without-pip "$staging/venv"
chart_python="$staging/venv/bin/python"
wheel="$staging/pip-25.3-py3-none-any.whl"
curl -fsSL -o "$wheel" 'https://files.pythonhosted.org/packages/44/3c/d717024885424591d5376220b5e836c2d5293ce2011523c9de23ff7bf068/pip-25.3-py3-none-any.whl'
printf '%s  %s\n' '9655943313a94722b7774661c21049070f6bbb0a1516bf02f7c8d5d9201514cd' "$wheel" | sha256sum --check
PYTHONPATH="$wheel" "$chart_python" -m pip --disable-pip-version-check install --no-input -r requirements.txt

if ((relay)); then
  npm ci --ignore-scripts --no-audit --no-fund
  npm rebuild better-sqlite3 --ignore-scripts=false
fi

data="$staging/results"
"$python" -u bench.py --out "$data"
if ((relay)); then
  node relay.mjs --out "$data"
  "$chart_python" summarize.py --out "$data"
else
  "$chart_python" summarize.py --out "$data" --skip-relay
fi
mkdir -p "$out"
cp -- "$data/"* "$out/"
printf 'Benchmark results written to %s\n' "$out"

#!/usr/bin/env bash
# gate.sh — run exactly what CI runs, locally, in one command.
#
# Why this exists: "run the gates" was a list in someone's head (ci.yml, plus a
# README paragraph, plus docs/superpowers plans). Copying 8 commands by hand
# meant a red gate was discovered in CI instead of before pushing, and the list
# drifted from ci.yml silently. No model, no orchestrator: this is bash.
#
# Usage:
#   scripts/gate.sh            # everything CI runs + acceptance + TS typecheck
#   scripts/gate.sh --fast     # fmt + clippy + cargo test (no release/build)
#   scripts/gate.sh --long     # + the 121 s long-deadline proof (~3 min)
#   scripts/gate.sh --parity   # only check this file still matches ci.yml
#   scripts/gate.sh --report   # also write docs/verification-<date>.md
#
# Exit 0 = every step passed. Exit 1 = a step failed; its command and output
# tail are printed, and the full log is in .gate/last.log.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2

FAST=0
LONG=0
PARITY_ONLY=0
REPORT=0
for arg in "$@"; do
  case "$arg" in
    --fast) FAST=1 ;;
    --long) LONG=1 ;;
    --parity) PARITY_ONLY=1 ;;
    --report) REPORT=1 ;;
    -h|--help) sed -n '2,24p' "$0"; exit 0 ;;
    *) echo "gate: unknown argument: $arg" >&2; exit 2 ;;
  esac
done

# The 121-second proof is opt-in: it is the only step that costs real wall clock.
LONG_FLAG=""
[ "$LONG" = 1 ] && LONG_FLAG="--long-timeout-proof"

RUST_TESTS=$(grep -c '#\[test\]' src/*.rs tests/*.rs | awk -F: '{s+=$2} END{print s}')

# name|shell command. Keep this list equal to .github/workflows/ci.yml; the
# parity check fails when a CI `run:` line is not covered here.
steps=(
  "fmt|cargo fmt --all -- --check"
  "test|cargo test --locked"
  "release-build|cargo build --locked --release"
  "scanner|python3 -m unittest discover -s scripts -p test_scan_automation.py -v"
  "benchmark|python3 scripts/benchmark.py --binary target/release/replant"
  'acceptance|d=$(mktemp -d /tmp/replant-acceptance.XXXXXX) && rmdir "$d" && python3 scripts/issue1_acceptance.py --binary target/release/replant --out "$d" --host 127.0.0.1 $LONG_FLAG | grep -q "\"status\": \"PASS\""; rc=$?; [ $rc = 0 ] && echo "acceptance PASS ($d/report.json)" || { echo "acceptance FAIL: $d/report.json"; tail -20 "$d/report.json" 2>/dev/null; }; exit $rc'
  "python-sdk|cd sdk/python && python3 -m unittest -v test_client.py test_adapters.py"
  "ts-sdk|cd sdk/typescript && node --test test.mjs"
  "ts-typecheck|cd sdk/typescript && npx -y -p typescript tsc --noEmit --strict --target es2022 --module esnext --moduleResolution bundler typecheck.ts"
  "n8n-node|cd n8n-nodes-replant && node --test test/node.test.js"
)
# clippy is not in ci.yml but README/FLEET call it part of "done"; --fast keeps
# it because it is the 20-second gate that catches most real breakage.
fast_steps=(
  "fmt|cargo fmt --all -- --check"
  "clippy|cargo clippy --all-targets --locked -- -D warnings"
  "test|cargo test --locked"
)
[ "$FAST" = 1 ] && steps=("${fast_steps[@]}")

# Every CI `run:` line must appear in this script, verbatim. Cheap, and it is
# the only thing that stops the two lists from disagreeing. One direction only:
# CI must be a subset of gate.sh, because that is what makes "green here" mean
# "green there". Extra local steps (clippy) are allowed.
parity() {
  local ci=.github/workflows/ci.yml missing=0 line cmd
  [ -f "$ci" ] || { echo "gate: no $ci to check against" >&2; return 2; }
  while IFS= read -r line; do
    cmd=${line#*- run: }
    [ "$cmd" != "$line" ] || continue
    [ -n "$cmd" ] || continue
    grep -qF -- "$cmd" "$0" || { echo "gate: ci.yml runs a command this script does not: $cmd"; missing=1; }
  done < "$ci"
  [ "$missing" = 0 ] && echo "gate: parity ok, every ci.yml run command is covered"
  return "$missing"
}

if [ "$PARITY_ONLY" = 1 ]; then parity; exit $?; fi

if [ "$FAST" = 0 ] && [ -x "$HOME/dev/loom/gates/disk-guard.sh" ]; then
  "$HOME/dev/loom/gates/disk-guard.sh" --path . --min-free-gb 10 || exit 1
fi

mkdir -p .gate
log=.gate/last.log
: > "$log"
failed=""
start=$(date +%s)
echo "gate: $RUST_TESTS Rust #[test] functions, ${#steps[@]} steps, fast=$FAST"

for entry in "${steps[@]}"; do
  name=${entry%%|*}
  cmd=${entry#*|}
  printf '%-14s ' "$name"
  step_start=$(date +%s)
  # shellcheck disable=SC2086
  if out=$(bash -c "$cmd" 2>&1); then
    took=$(( $(date +%s) - step_start ))
    echo "PASS ($took""s)"
    { echo "=== $name PASS $took"; echo "$out"; } >> "$log"
  else
    took=$(( $(date +%s) - step_start ))
    echo "FAIL ($took""s)"
    { echo "=== $name FAIL $took: $cmd"; echo "$out"; } >> "$log"
    echo "$out" | tail -25 | sed 's/^/    /'
    failed=$name
    break
  fi
done

elapsed=$(( $(date +%s) - start ))
if [ -n "$failed" ]; then
  echo "gate: FAILED at '$failed' after ${elapsed}s; full log: $log" >&2
  exit 1
fi
echo "gate: PASS in ${elapsed}s ($RUST_TESTS Rust tests); full log: $log"

if [ "$REPORT" = 1 ]; then
  doc="docs/verification-$(date +%F).md"
  {
    echo "# Gate run $(date -Iseconds)"
    echo
    echo "Produced by \`scripts/gate.sh --report\` on \`$(hostname)\`, rust $(rustc --version),"
    echo "at commit \`$(git rev-parse HEAD)\` (\`$(git rev-parse --abbrev-ref HEAD)\`)."
    echo "Step commands are the ones in \`.github/workflows/ci.yml\`; timings are wall clock."
    echo
    echo "- Rust \`#[test]\` functions in tree: $RUST_TESTS"
    echo "- Steps: ${#steps[@]}, total ${elapsed}s"
    echo
    echo '| step | verdict | seconds |'
    echo '|---|---|---|'
    grep -E '^=== ' "$log" | sed -E 's/^=== ([^ ]+) (PASS|FAIL) ([0-9]+).*/| \1 | \2 | \3 |/'
    echo
    echo "Full step output: \`.gate/last.log\` (not committed)."
  } > "$doc"
  echo "gate: report written to $doc"
fi

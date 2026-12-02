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
#   scripts/gate.sh --live     # + live n8n claims against a docker container (~3 min)
#   scripts/gate.sh --model    # + the live-model n8n token measurement (~2 min, needs a model API)
#   scripts/gate.sh --parity   # only check this file still matches ci.yml
#   scripts/gate.sh --report   # also write docs/verification-<date>.md
#
# Exit 0 = every step passed. Exit 1 = a step failed; its command and output
# tail are printed, and the full log is in .gate/last.log.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2

FAST=0
LONG=0
LIVE=0
MODEL=0
PARITY_ONLY=0
REPORT=0
for arg in "$@"; do
  case "$arg" in
    --fast) FAST=1 ;;
    --long) LONG=1 ;;
    --live) LIVE=1 ;;
    --model) MODEL=1 ;;
    --parity) PARITY_ONLY=1 ;;
    --report) REPORT=1 ;;
    -h|--help) sed -n '2,30p' "$0"; exit 0 ;;
    *) echo "gate: unknown argument: $arg" >&2; exit 2 ;;
  esac
done

# The 121-second proof is opt-in: it is the only step that costs real wall clock.
# The flag is a separate variable, exported, because each step runs in a `bash -c`
# subshell: an unexported variable expands to nothing and --long silently does
# nothing (that happened — the run "passed" in 2s without running the proof), and
# `${LONG:+...}` would wrongly expand for LONG=0, since "0" is a set value.
LONG_FLAG=""
[ "$LONG" = 1 ] && LONG_FLAG="--long-timeout-proof"
export LONG_FLAG

RUST_TESTS=$(grep -c '#\[test\]' src/*.rs tests/*.rs | awk -F: '{s+=$2} END{print s}')

# name|shell command. Keep this list equal to .github/workflows/ci.yml; the
# parity check fails when a CI `run:` line is not covered here.
steps=(
  "fmt|cargo fmt --all -- --check"
  "test|cargo test --locked"
  "release-build|cargo build --locked --release"
  "scanner|python3 -m unittest discover -s scripts -p test_scan_automation.py -v"
  "benchmark|python3 scripts/benchmark.py --binary target/release/replant"
  'acceptance|d=$(mktemp -u /tmp/replant-acceptance.XXXXXX) && python3 scripts/issue1_acceptance.py --binary target/release/replant --out "$d" --host 127.0.0.1 $LONG_FLAG > /tmp/acceptance.json 2>&1; rc=$?; tail -3 /tmp/acceptance.json; [ $rc = 0 ] && rm -rf "$d"; exit $rc'
  "python-sdk|cd sdk/python && python3 -m unittest -v test_client.py test_adapters.py"
  "ts-sdk|cd sdk/typescript && node --test test.mjs"
  "ts-typecheck|cd sdk/typescript && npx -y -p typescript tsc --noEmit --strict --target es2022 --module esnext --moduleResolution bundler typecheck.ts"
  "n8n-node|cd n8n-nodes-replant && node --test test/node.test.js"
)
# --live: the same claims through a real n8n in a throwaway container. Opt-in,
# because it needs docker and the image, and costs ~3 minutes of container boot.
if [ "$LIVE" = 1 ]; then
  steps+=('n8n-live|d=$(mktemp -u /tmp/replant-live.XXXXXX); python3 scripts/n8n_live_gate.py --binary target/release/replant --out "$d"; rc=$?; [ $rc = 0 ] && rm -rf "$d"; exit $rc')
fi
# --model: the headline claim (one planner call, then replays) measured with a
# real model inside n8n. Needs REPLANT_LLM_URL (and key, if any) plus docker; the
# claim is about token accounting, so a fixture "planner" would prove nothing.
if [ "$MODEL" = 1 ]; then
  : "${REPLANT_LLM_URL:?gate --model needs REPLANT_LLM_URL, e.g. http://host:8088/v1/chat/completions}"
  steps+=('n8n-model|d=$(mktemp -u /tmp/replant-model.XXXXXX); python3 scripts/n8n_runtime_benchmark.py --iterations 10 --directory "$d" --host 127.0.0.1 --container n8nio/n8n:latest; rc=$?; [ $rc = 0 ] && rm -rf "$d"; exit $rc')
fi
# clippy is not in ci.yml but README/FLEET call it part of "done"; --fast keeps
# it because it is the 20-second gate that catches most real breakage.
fast_steps=(
  "fmt|cargo fmt --all -- --check"
  "clippy|cargo clippy --all-targets --locked -- -D warnings"
  "test|cargo test --locked"
)
[ "$FAST" = 1 ] && steps=("${fast_steps[@]}")

# Every command CI runs must appear in this script. Cheap, and it is the only
# thing that stops the two lists from disagreeing. One direction only: CI must be
# a subset of gate.sh, because that is what makes "green here" mean "green there".
# Extra local steps (clippy, container live gate) are allowed.
#
# Extracted with awk rather than a line grep, because all three YAML spellings
# must count and missing one is exactly how the lists drifted before:
#   - run: cmd
#   - run: |          (and >-, and a bare `run:`)
#       cmd
parity() {
  local ci=.github/workflows/ci.yml missing=0 fragment checked=0
  [ -f "$ci" ] || { echo "gate: no $ci to check against" >&2; return 2; }
  # Print every shell line a `run:` key contributes, dedented and in order.
  local commands
  commands=$(awk '
    function indent_of(s,  i) { i = 1; while (i <= length(s) && substr(s,i,1) == " ") i++; return i - 1 }
    /^[[:space:]]*(-[[:space:]]+)?run:/ {
      line = $0
      sub(/^[[:space:]]*(-[[:space:]]+)?run:[[:space:]]*/, "", line)
      sub(/[[:space:]]+$/, "", line)
      if (line != "|" && line != ">" && line != ">-" && line != "|-" && line != "") {
        print "@@ " line
        block = 0
      } else {
        block = 1
        base = indent_of($0)
        print "@@"
      }
      next
    }
    block {
      if ($0 ~ /^[[:space:]]*$/) next
      if (indent_of($0) <= base) { block = 0; next }
      line = $0
      sub(/^[[:space:]]+/, "", line)
      print line
    }
  ' "$ci")
  # One comparison per `run:` step. Shell separators are removed from both sides
  # before comparing: `a; b` and `a` newline `b` are the same script, and a YAML
  # block scalar turns one into the other. Comparing raw text would demand the two
  # files be byte-identical, forcing valid shell to be rewritten to please the
  # checker — which is how a gate starts testing itself instead of the code.
  local step="" fragment
  local self_norm
  self_norm=$(mktemp)
  # One line, separators gone: both files are collapsed the same way so a
  # multi-line YAML block can match a one-line gate.sh entry.
  tr '\n' ' ' < "$0" | sed -e 's/[[:space:]][[:space:]]*/ /g' -e 's/; */ /g' > "$self_norm"
  flush() {
    [ -n "$step" ] || return 0
    checked=$((checked + 1))
    grep -qF -- "$step" "$self_norm" \
      || { echo "gate: ci.yml runs a command this script does not:"; echo "    $step"; missing=1; }
    step=""
  }
  normalise() {
    # Strip the YAML scalar quoting too (`run: 'cmd'` keeps the quotes as literal
    # text otherwise), so a quoted one-liner compares equal to the bare form.
    printf '%s' "$1" | sed -e 's/^ *//' -e 's/ *$//' \
                               -e "s/^'//" -e "s/'\$//" \
                               -e 's/^"//' -e 's/"$//' \
                               -e 's/[[:space:]][[:space:]]*/ /g' -e 's/; */ /g'
  }
  while IFS= read -r fragment; do
    if [ "$fragment" = "@@" ] || [ "${fragment#@@ }" != "$fragment" ]; then
      flush
      [ "$fragment" = "@@" ] && continue
      fragment=${fragment#@@ }
    fi
    fragment=$(normalise "$fragment")
    [ -n "$fragment" ] || continue
    case "$fragment" in
      '#'*) continue ;;
      *'${{'*) continue ;;
    esac
    step=$(normalise "${step:+$step }$fragment")
  done <<< "$commands"
  flush
  rm -f "$self_norm"
  [ "$missing" = 0 ] && echo "gate: parity ok, all $checked ci.yml steps covered"
  return "$missing"
}

if [ "$PARITY_ONLY" = 1 ]; then parity; exit $?; fi

# core.fileMode=false makes git ignore the executable bit entirely: `chmod +x` is
# silently dropped on commit. That cost four attempts on this repo — each "fixed"
# and then reverted by the next commit — while the README told people to run
# `./scripts/gate.sh`. It is a per-clone setting, so it must be checked, not
# assumed. Only meaningful on Linux/macOS; on Windows the bit does not exist.
if [ "$(git config core.fileMode)" = "false" ]; then
  echo "gate: WARNING — core.fileMode=false: executable bits are not tracked." >&2
  echo "      A 'chmod +x' will be silently dropped on the next commit." >&2
  echo "      fix: git config core.fileMode true" >&2
fi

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

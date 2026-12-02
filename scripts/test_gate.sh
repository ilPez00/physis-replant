#!/usr/bin/env bash
# test_gate.sh — prove scripts/gate.sh can PASS and can FAIL, so it is a gate
# and not a wrapper that always exits 0.
#
# A gate that cannot fail is decoration. This runs the real script three times
# in a scratch copy of the repo (never the working tree) and asserts:
#   1. --parity passes on an untouched checkout;
#   2. --parity fails when ci.yml gains a command the script does not run;
#   3. --fast fails when a test is broken.
# Usage: scripts/test_gate.sh          (needs no network; ~1 min)
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2

scratch=$(mktemp -d "${TMPDIR:-/tmp}/gate-selftest.XXXXXX")
trap 'rm -rf "$scratch"' EXIT
repo=$(mktemp -d "$scratch/repo.XXXXXX")
git archive HEAD | tar -x -C "$repo" || { echo "selftest: git archive failed" >&2; exit 2; }
# cp would drop the exec bit; the gate is invoked as ./scripts/gate.sh.
install -m 0755 scripts/gate.sh "$repo/scripts/gate.sh"
# Compare the working-tree pair, not HEAD: gate.sh and ci.yml are edited
# together, so testing the committed ci.yml against a new gate.sh reports a
# false failure (and the reverse would report a false pass).
install -m 0644 .github/workflows/ci.yml "$repo/.github/workflows/ci.yml"
cd "$repo" || exit 2

fail=0
check() { # label expected-rc actual-rc
  if [ "$2" = "$3" ]; then
    echo "selftest: PASS — $1 (exit $3)"
  else
    echo "selftest: FAIL — $1: expected exit $2, got $3"
    fail=1
  fi
}

./scripts/gate.sh --parity >/dev/null 2>&1
check "parity accepts a checkout whose ci.yml it covers" 0 $?

cp .github/workflows/ci.yml "$scratch/ci.yml"
printf '      - name: uncovered block step\n        run: |\n          echo uncovered-CI-command\n' >> .github/workflows/ci.yml
./scripts/gate.sh --parity >"$scratch/parity.out" 2>&1
check "parity rejects a block-style ci.yml step the script does not run" 1 $?
grep -q "uncovered-CI-command" "$scratch/parity.out" \
  && echo "selftest: PASS — parity named the uncovered block command" \
  || { echo "selftest: FAIL — parity did not name the uncovered block command"; fail=1; }
cp "$scratch/ci.yml" .github/workflows/ci.yml

# Break a test for real: the gate must go red, not warn.
printf '\n#[test]\nfn selftest_must_fail() { assert_eq!(1, 2); }\n' >> tests/effectiveness.rs
cargo fmt --all >/dev/null 2>&1 # the injected test must fail on assertion, not on style
./scripts/gate.sh --fast >"$scratch/fast.out" 2>&1
check "fast gate fails when a test fails" 1 $?
grep -q "FAILED at 'test'" "$scratch/fast.out" \
  && echo "selftest: PASS — failure named the failing step" \
  || { echo "selftest: FAIL — failure did not name the failing step"; fail=1; }

exit "$fail"

# Dev-gate design: one command, checked against CI

Design for `docs/superpowers/plans/2026-12-02-dev-gates.md`.

## The problem this solves

Nothing was wrong with the engine. What was wrong was that "the gates pass"
could be true while the end-to-end contract was broken, because:

- `ci.yml` had 9 steps, `scripts/gate.sh` did not exist, and the acceptance suite
  (`scripts/issue1_acceptance.py`) was in neither — it ran only when a human
  remembered it;
- the README's gate counts were stale (25 vs 82 actual tests);
- the two claims the project is *about* — replay under n8n, and the 99% token
  saving — had no command that produced them. The n8n claims test had drifted
  from `miss` to `stale` semantics and could not pass against its own engine;
- the live-model benchmark could not run at all on this host.

Every one of those is a **verification** defect, which is why the fix is a gate
rather than a feature.

## Shape

```
scripts/gate.sh          the command a human and CI both mean by "green"
scripts/test_gate.sh     proves gate.sh can fail (a gate that cannot fail is decoration)
scripts/n8n_live_gate.py          ephemeral container + bridge + the 7 claims
scripts/n8n_claims_workflows.py   generates the 3 workflows the claims test drives
scripts/n8n_runtime_benchmark.py  live-model token measurement (--container)
```

### Why parity, and why only one direction

`gate.sh --parity` fails when `ci.yml` runs something `gate.sh` does not. The
reverse (gate.sh doing something CI does not) is allowed on purpose: `clippy` and
the container runs are local-only, and forcing them into CI would either slow the
unit job or add a model dependency.

The failure this prevents is not hypothetical: it happened twice while building
this. Once when a block-style `run: |` step was invisible to the original
line-grep, and once when a YAML scalar quoting difference made parity demand the
two files be byte-identical, which pushed valid shell to be rewritten to satisfy
the checker. Both are recorded in the commit that fixed them, and both are
covered by `test_gate.sh`.

### Why the live claims run in a container

The bridge and the tools are the artifacts under test; n8n is the *client*. A
container gives a clean n8n, a clean database and a clean webhook registry per
run, which matters because stale `webhook_entity` rows from a previous run block
publishing and the failure looks like "the workflow did not activate". Fresh
everything, and the harness tears it down even on failure.

The alternative — driving the deployed bridge, which is what happened first —
mutates a real store (120 records / 136 replays accumulated) and cannot be
re-run safely by anyone else.

### Why the live-model run needs `--container` here

Host npm n8n 2.50.5 never built its `sqlite3` native bindings:

```
$ node -e "require('sqlite3')"
Error: Could not locate the bindings file.
```

So every sqlite command retries the connection and hangs — measured at 7
minutes. That reads as "n8n is slow" rather than "n8n is broken", which is why
the benchmark went unrun for a month. Running the CLI inside the image fixes it;
the constraint is that no n8n server may run in that same container, because
`n8n execute` starts its own task broker on 5679.

## Contracts

- `gate.sh` exit 0 means every step it lists passed, and every step `ci.yml` lists
  is in that list (enforced by `--parity`).
- Each step that creates a directory removes it on success. A failing step keeps
  its directory for inspection.
- `n8n_live_gate.py` exit 0 = all seven claims passed; 1 = a claim failed
  (`report.json` names it); 2 = the harness could not start.
- Evidence files are the harness's own `report.json`; where a file was assembled
  by hand, the evidence index says so.

## Limits, stated rather than implied

- Parity compares commands, not semantics: a step could be in both files and
  still be wrong.
- `--model` needs a model endpoint, so it is not in CI; no key or a dead endpoint
  would red the gate for reasons unrelated to the repo.
- `--live` needs Docker and pulls a ~1.3 GB image on a cold cache.
- The benchmark's 10 iterations at 452 tokens is one model on one host; it
  measures token accounting, not an invoice.

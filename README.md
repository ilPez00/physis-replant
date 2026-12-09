# physis-replant — Deterministic LLM Agent Workflow Replay

### Stop paying an LLM to do the same task twice.

Record a verified tool recipe once. Re-run the **real actions and checks** forever after — no inference, no cached side-effect responses. Local, auditable, and deliberately narrow.

**Measured inside n8n: 100 iterations, 99% fewer LLM tokens (100 calls vs 1; 45,200 vs 452 tokens).** Both arms executed 100 real actions and 100 independent checks.

[![CI](https://github.com/ilPez00/physis-replant/actions/workflows/ci.yml/badge.svg)](https://github.com/ilPez00/physis-replant/actions/workflows/ci.yml)
![Rust](https://img.shields.io/badge/rust-1.89%2B-orange)
![Status](https://img.shields.io/badge/status-experimental-yellow)
![License](https://img.shields.io/badge/license-Apache--2.0-blue)

---


> **TL;DR.** Record a verified tool recipe once; replay the real actions + checks forever,
> no inference, no cached side effects. **Measured in a real n8n loop: 99% fewer tokens**
> (45,200 → 452 over 100 iterations; 100 vs 1 model calls; both arms ran 100 real actions +
> 100 independent checks). Experimental, deliberately narrow; not on crates.io/npm yet.
> **Evidence:** CI green on `main`; the last executed `cargo test --locked` run
> (2026-12-02, `scripts/gate.sh`) reported 82 Rust tests passing. The tree now
> holds 92 `#[test]` cases (38 unit + 54 integration, counted 2026-12-09), so
> re-run the gate before quoting a count. Walkthrough: [docs/walkthrough-n8n-2026-11-21.md](docs/walkthrough-n8n-2026-11-21.md).

## Run the gates

One command, no model, no orchestrator — it is bash and it runs what CI runs:

```sh
scripts/gate.sh --fast      # fmt + clippy + cargo test      (~35 s)
scripts/gate.sh             # everything ci.yml runs + strict TS typecheck (~1 min)
scripts/gate.sh --live      # + live n8n claims in a docker container (~2 min)
scripts/gate.sh --long      # + the 121 s long-deadline proof (~3 min)
scripts/gate.sh --model    # + live-model n8n token measurement (~4 min, needs a model API)
scripts/gate.sh --parity    # only: does gate.sh still cover every ci.yml command?
scripts/gate.sh --report    # also writes docs/verification-<date>.md
scripts/test_gate.sh        # prove the gate can fail (self-test, ~1 min)
```

`--parity` is what keeps the list from drifting: it fails, naming the command, when
`.github/workflows/ci.yml` runs something `gate.sh` does not — including
block-style `run: |` steps, which is how the lists drifted before. The self-test
asserts both directions — green on an untouched checkout, red and *naming the
failing step* when a test is broken or a CI command is uncovered.

The gate includes `scripts/issue1_acceptance.py` (real CLI/HTTP/SDK/MCP effects,
1 s). `--live` runs the seven n8n claims against a real n8n in a throwaway
container; what that needs and what it asserts is in
[`docs/n8n-live-gate.md`](docs/n8n-live-gate.md). `--long` adds the 121-second
long-deadline proof. Receipts for all of these are in
[`docs/evidence/`](docs/evidence/README.md).

## The problem

Agents are great at figuring out a task once and terrible at remembering it.

A recurring workflow — sync a CRM, reconcile a file, restart a service, build a report — pays the model again on every run. Prompt caching discounts the prefix, but the model still runs, still emits tokens, and can still choose a different tool call. Workflow-memory tools inject a plan into the prompt; the model still gets called.

`replant` records the **typed tool recipe** behind a successful run, verifies it with independent checks, and re-executes that recipe on later identical requests. The model is not consulted again until something actually changes.

## How it works

```
first request ──▶ your LLM/planner ──▶ typed recipe ──▶ execute actions ──▶ independent checks
                                                              │
                                                              ▼
                                                     persist + receipt
later request ──▶ exact request match? ──▶ re-execute actions ──▶ checks ──▶ receipt
                         │ no
                         ▼
                    status: miss  (call the planner again)
```

The engine never returns a cached tool result as if the action happened. It runs the action and the check again, every time.

## What gets remembered

- the exact `{prompt, input, context}` request,
- the structured cognition/provenance trace,
- the typed recipe (registered tool names + JSON inputs),
- the tool/registry/engine fingerprints that produced it,
- every record/replay decision in an append-only receipt journal.

A replay is denied when the request, context, tool implementation, registry, or engine changed; when a prior execution failed or was interrupted; or when the journal/index is inconsistent. Failures are errors or `blocked`, never a silent retry of partial work.

## Quickstart

```sh
cargo build --release

# 1. Register trusted tools. A model may name them, never choose an executable.
cat > tools.json <<'JSON'
{
  "increment": {
    "kind": "action",
    "program": "/usr/bin/python3",
    "args": ["examples/fixture_tools.py", "increment", "/tmp/replant-demo"],
    "fingerprint_files": ["examples/fixture_tools.py"],
    "timeout_ms": 2000
  },
  "verify": {
    "kind": "check",
    "program": "/usr/bin/python3",
    "args": ["examples/fixture_tools.py", "verify", "/tmp/replant-demo"],
    "fingerprint_files": ["examples/fixture_tools.py"],
    "timeout_ms": 2000
  }
}
JSON

# 2. Ask: does this exact task already have a verified recipe?
echo '{"prompt":"increment once","input":{"amount":1},"context":{"workflow":"demo-v1"}}' \
  | replant run --store /tmp/replant-state --tools tools.json
# -> {"status":"miss", ...}

# 3. Let the planner supply a recipe once. record executes and checks it.
echo '{"request":{...},"recipe":{"steps":[{"tool":"increment","input":{"amount":1}}],"checks":[{"tool":"verify","input":{}}]},"trace":{...}}' \
  | replant record --store /tmp/replant-state --tools tools.json
# -> {"status":"succeeded","operation":"record", ...}

# 4. Repeat the same request. No planner. The action and check run again.
echo '{"prompt":"increment once","input":{"amount":1},"context":{"workflow":"demo-v1"}}' \
  | replant run --store /tmp/replant-state --tools tools.json
# -> {"status":"succeeded","operation":"replay","provider_calls":0, ...}
```

Full request/record shapes and the n8n adapter: [`examples/n8n/README.md`](examples/n8n/README.md).
Long-running tools, failed-process diagnostics, stale recipe recovery, multi-role
registries and opt-in input bindings: [`docs/ops-recipes.md`](docs/ops-recipes.md).

## Scan an automation before proposing replay

The [read-only audit scanner](docs/automation-audit.md) accepts n8n exports,
one authorized n8n API workflow, or explicit public prospect pages. It writes
JSON/Markdown evidence and real Replant scan/check receipts without executing
customer workflows. Static candidates are not verified replay eligibility;
missing usage stays unknown and customer savings remain unmeasured.
See [potential collaborators and public contact routes](docs/prospects-2026-11-05.md).

## Measured inside a real n8n loop

**n8n 2.46.5** originally; **re-measured on n8n 3.4.1 on 2026-12-02** and
reproduced exactly (see the 10-row below). Loop Over Items (batch size 1), local
`gemma4-e2b-heretic-Q4_K_M`. The **HTTP Request model node runs inside n8n**.
Python only imports/starts the workflows and checks their results; it does not
call the model in this test. Both arms start without a matching recipe.

Task: increment a real file counter once, then independently verify the change.
Baseline plans every iteration. Replant looks up the exact request first,
plans/records on the first miss, then re-executes the verified recipe.

| Completed iterations per arm | LLM calls: baseline / Replant | Baseline tokens | Replant tokens | Tokens saved | Saved |
|---:|---:|---:|---:|---:|---:|
| 1 | 1 / 1 | 452 | 452 | 0 | 0.0% |
| 5 | 5 / 1 | 2,260 | 452 | 1,808 | **80.0%** |
| 10 | 10 / 1 | 4,520 | 452 | 4,068 | **90.0%** |
| 25 | 25 / 1 | 11,300 | 452 | 10,848 | **96.0%** |
| 50 | 50 / 1 | 22,600 | 452 | 22,148 | **98.0%** |
| **100** | **100 / 1** | **45,200** | **452** | **44,748** | **99.0%** |

Rows are measured cumulative checkpoints from the same two 100-item executions,
not extrapolations or separate trials. **Both arms completed 100 real actions
and 100 successful independent checks.** Replant recorded once and replayed 99
times; no actions were replaced by cached-success responses.

Totals come from every model response's required usage telemetry, including
reported prompt-cache tokens. Retries were disabled. This measures tokens and
avoided inference calls, **not paid invoice savings**. It proves exact-repeat
reuse, not arbitrary changing tasks. A fixed workflow written by hand can skip
the LLM entirely; Replant addresses recipes initially supplied by an agent.

Reproduce with [`scripts/n8n_runtime_benchmark.py`](scripts/n8n_runtime_benchmark.py)
and the [n8n instructions](examples/n8n/README.md#actual-n8n-loop-with-a-live-model).
On a host whose npm n8n has no `sqlite3` bindings (this one), add
`--container n8nio/n8n:latest`; `scripts/gate.sh --model` does that for you and
asserts the numbers above. Requirements and traps:
[`docs/n8n-live-gate.md`](docs/n8n-live-gate.md).
See the [runtime report](docs/n8n-runtime-2026-11-05.md) and
[machine-readable results](docs/n8n-runtime-2026-11-05.json).

Earlier OpenRouter measurement: 16,212 vs 162 tokens over 100 iterations using
`nvidia/nemotron-3-ultra-550b-a55b:free`. That older test called the planner from
Python, not from an n8n model node; see
[`docs/verification-2026-11-04.md`](docs/verification-2026-11-04.md).

## Not another cache

| | Prompt cache | Response replay<br>(agentrr, tracefork) | Workflow memory<br>(AWM) | **replant** |
|---|---|---|---|---|
| Repeats the real action? | no | no — returns recorded bytes | no — injects a plan into the prompt | **yes** |
| Runs independent checks before reuse? | no | no | no | **yes** |
| Invalidates on tool implementation change? | no | no | no | **yes** |
| Works for side-effecting tools? | n/a | no (replay must avoid side effects) | n/a | **yes, explicitly** |
| Local / self-hosted? | provider-side | varies | varies | **yes** |
| Audit trail for every decision? | no | partial | no | **yes** |

Record/replay is a crowded space for **debugging** (agentrr, tracefork, hetu, agent-blackbox) and for **browser actions** (Stagehand/Browserbase). `replant` is for the narrower, harder case: repeated side-effecting automation where a stale or wrong replay is worse than paying for a model call.

## Safety model

- **Operator-owned tools.** A model chooses only a registered name and JSON input. Executable and argv are fixed by the operator.
- **Independent checks.** A recipe with no check is rejected. Checks must inspect real state, not trust the planner.
- **Fail closed.** Failed/interrupted runs block replay until effects are inspected and a fresh `record` is explicitly authorized. `rerecord` is only for an indexed, previously verified recipe with a clean execution history. Corrupt state is an error, not a reset.
- **Exact invalidation.** Request, context, tool/registry/engine fingerprints are part of the match.
- **Bounded.** 1 MiB requests, 32 calls per recipe, 64 KiB tool input/stdout verification bounds, operator-selected deadlines up to 30 minutes per tool, and process-group cleanup. Failed receipts preserve bounded stdout and a stderr tail; truncation is explicit and never verifies success.
- **No rollback, no exactly-once.** A check can fail after an action ran. Inspect effects before re-recording.

Not a sandbox: tools run as the current user, and registry authorization is not a permission system. See the [safety model](#safety-model) and the n8n notes.

## Interfaces

| Interface | Use it for |
|---|---|
| CLI | `run`, `record`, `rerecord`, `approve`, `reject`, `undo`, `show`, `history`, `stats` |
| HTTP bridge (`replant serve`) | n8n or any language; bearer auth, `/run`, `/record`, `/rerecord`, `/inspect` (read-only), `/approve`, `/reject`, `/undo`, `/stats` |
| **MCP server** (`replant mcp`) | any MCP agent; 8 tools, stdio JSON-RPC |
| **n8n community node** | `n8n-nodes-replant/`, native operations + credential |
| **Python SDK** | `sdk/python/replant_client.py`, stdlib only |
| **TypeScript SDK** | `sdk/typescript/`, JS + `.d.ts`, no build step |
| **Adapters** | LangChain, CrewAI, AutoGen shims in `sdk/python/adapters/` |

MCP configuration:

```json
{"mcpServers":{"replant":{"command":"replant","args":["mcp","--store","/private/state","--tools","/operator/tools.json"]}}}
```

## Near-match review and undo

Exact match is the default. When an exact request misses, `run` proposes up to
three **near matches** (same context, token similarity ≥ 0.80) with
`status: review`. Nothing executes until a human or policy calls `approve`; a
`reject` suppresses that candidate for that request. Approve re-executes the
candidate recipe under the new request and only learns it if the checks pass.
For recipes opting in with `bind_inputs: true`, declared `$input` bindings use
that newly approved request. Without the opt-in, existing call inputs remain
literal. A changed input or context never becomes an automatic replay.

An exact request whose recorded implementation fingerprint changed returns
`status: stale` and the stored recipe/id without executing anything. After
reviewing the change and authorizing repeated effects, call `rerecord` with
`{"id":"<record-id>"}` to execute and independently check it under current
tools. No client automatically re-records a stale or failed operation.

Recipes may declare `undo` steps (registered as `kind: "undo"`). They run in
reverse when an action succeeds and a later check fails, and can be invoked
explicitly with `undo`, reading `{"id":"<record-id>"}` on stdin. Compensation is operator-declared, not a
transaction: a failed undo is reported, and replay stays blocked until a new
record.

## Roadmap

1. ~~MCP server~~ — shipped in v0.3.
2. ~~n8n community node~~ — shipped as a node package; not yet on npm.
3. ~~SDKs + framework adapters~~ — shipped as thin, tested clients/shims.
4. ~~Near-match review queue~~ — shipped with token similarity; embeddings are not used.
5. ~~Compensation/undo recipes~~ — shipped, operator-declared.
6. ~~Reproducible verification~~ — `scripts/gate.sh` (one command, parity-checked
   against CI), a `live` CI job for the seven n8n claims, and a `--model` run that
   re-measures the token claim. Shipped unreleased 2026-12-02.
7. **Signed receipts + team policy sync** — the planned commercial layer.

### Next, in the order the evidence argues for

Each of these is a known gap with a reason, not a wish:

1. **Publish to crates.io and npm.** The README says "not yet published"; the n8n
   node is `0.1.0` and the SDKs are `0.3.0` with no registry presence. The gates
   now make this a cheap, checkable step rather than a leap. Naming caveat: npm
   already has a package called `replant`, so only `n8n-nodes-replant` is free.
   crates.io has no `physis-replant`.
2. **Per-recipe dependency fingerprints.** Today one registry file change
   invalidates every recipe using that registry (documented in
   `docs/ops-recipes.md` §3). The workaround — separate registries and stores — is
   operator burden, and the caveat is the most likely "why did my replay stop
   hitting" question a user will ask.
3. **A live-model run in CI, nightly.** `--model` is opt-in because it needs an
   endpoint. Budget lines and an endpoint secret would make the 90% number a
   regression test instead of a receipt that ages.
4. **Embeddings for near-match review.** Token similarity ships and is honest
   about its limit; embeddings would cover paraphrase. Nothing measured yet — this
   is a hypothesis, and per the project's own rule it needs a construction-matched
   control before it is called an improvement.
5. **Signed receipts + team policy sync** — the commercial layer, unchanged.

Not on the roadmap, and the reason: request *caching* of tool results (it would
break the side-effect contract), a web UI (the MCP and HTTP surfaces are the
integration points), and anything that infers a recipe without executing it
(the independent check is the product).


## License

Apache-2.0 for the entire core. No open-source feature gates, no BSL.

The planned commercial layer is separate and hosted/team-oriented: policy sync,
signed receipts, SSO, audit retention, and a managed recipe registry. It is not
in this repository. That is the open-core split.

## Status

v0.3.0, experimental, with the ops extensions above unreleased. Verification is
one command: `scripts/gate.sh`, which runs what CI runs and fails when the two
lists disagree. Current gate evidence is emitted by that command rather than
copied into prose: [`docs/verification-2026-12-02.md`](docs/verification-2026-12-02.md);
the claim receipts are in [`docs/evidence/`](docs/evidence/README.md), and the
live n8n requirements and traps in [`docs/n8n-live-gate.md`](docs/n8n-live-gate.md).

Covered on Linux: real CLI/subprocess effects, restart persistence, concurrent
writers, corruption, timeouts, near-match approval/rejection, compensation, MCP
stdio, and a live record→replay loop in n8n 3.4.1 (containerised, seven claims,
in CI). Not yet published to crates.io or npm.

If this saves you a model bill, star it and tell me which workflow you crystallized. If it breaks, open an issue with the receipt JSON — the journal is designed to make that debuggable.




## Verified 2026-12-02

Re-measured on current content rather than carried forward:

- `cargo test --locked`: **82 Rust tests passing, 0 failed** on that date. The
  current tree holds **92** `#[test]` cases — 38 unit and 54 integration
  (`binding_budget` 3, `effectiveness` 2, `governed` 2, `issue1_ops` 20,
  `mcp_stdout` 2, `replay_cli` 18, `v03_features` 7). The governance slice of
  2026-12-07 added `tests/governed.rs` and three `src/workflow.rs` tests, so
  the case count moved; the earlier "25 passed" figure was stale too.
- `scripts/gate.sh`: 10 steps PASS; CI green on the same commit, including the `live` job.
- **The n8n loop and the token claim were re-run**, which the previous version of this section said had not happened:
  - seven claims through a real n8n 3.4.1 in a throwaway container — record, replay×4, survives bridge restart, changed context/input miss, drift goes stale without executing, failed check blocks then re-record recovers, stats measured;
  - live model, 10 iterations: **10 calls / 4,520 tokens → 1 call / 452 tokens (90.0%)**, both arms 10 real actions and 10 passing independent checks. This reproduces the table above exactly.
- One real action ran **121.15 s** under the long-deadline proof, past the former 120 s cap.

Receipts: [`docs/evidence/`](docs/evidence/README.md). Reproduce with
`scripts/gate.sh` (and `--live` / `--long` / `--model`).

### Earlier: 2026-11-21

- `cargo test --locked` on a fresh `--depth 1` checkout: 25 tests then; superseded by the 82 above.
- GitHub Actions CI on `main`: success (2026-11-21T11:31Z).
- n8n measurement was not re-run on that date (needs n8n + a model); it has been re-run since — see 2026-12-02.

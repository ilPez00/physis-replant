# Changelog

## Unreleased

### Added
- Governed record maturity + expiry (Programme D slice): every lookup
  receipt now carries the record's derived `maturity`
  (`observed`/`supported`/`accepted`, consecutive independently-verified
  replays from the journal — promotion is earned, never stored; a failed
  replay resets the streak). Records gain `expires_at`: `record` accepts
  an optional `ttl_ms` (default 90 days, `0` = never); lookups past
  expiry refuse as `stale` with `expired: true` instead of replaying an
  aged-out verification. `stats` gains `expired_lookups`,
  `records_supported`, `records_accepted`, `records_expired`. Records
  written before expiry existed never expire (grandfathered).
- Long-lived servers (`mcp`, `serve`) re-read the tool registry when the file
  changes: an operator edit lands on the next message, no restart needed. A file
  that no longer validates keeps the last valid registry in service and the
  failure is reported in `registry_error` on the call, plus `stats.registry`
  (`path`, `tools`, `policy_hash`, `rejected_file`). (issue #5)
- Receipts carry `at` (millis since UNIX_EPOCH) and `stats` carries
  `last_stale_at`, so a cumulative `stale` counter can be dated instead of
  guessed. Receipts written before this change stay valid; their timestamp is
  unknown, not zero.
- Explicit `rerecord` in the library, CLI, HTTP bridge, MCP, SDKs and n8n node:
  re-execute a current indexed verified recipe with current tools and checks.
- Operator-owned `timeout_ms` values up to 1,800,000 ms (30 minutes), retaining
  the 30-second default, bounded I/O and process-group cleanup.
- Registry `kinds` role sets as an alternative to legacy `kind`, with explicit
  per-phase authorization and no implicit action permission.
- Opt-in recipe `bind_inputs: true` and typed `$input` key/JSON Pointer bindings
  across actions, preconditions, checks and undo; complete preflight before effects.
- n8n Request Timeout setting for explicitly authorized long recipes.

### Changed
- Exact fingerprint drift returns `stale` with the stored recipe/id, not an
  ordinary `miss`. This does not execute tools or automatically retry.
- Stats include a `stale` lookup count; successful re-records count as verified records.
- Rust callers constructing public structs must supply the new fields (see
  `docs/ops-recipes.md`); legacy registry/recipe JSON remains supported.

### Verification
- `scripts/gate.sh` runs exactly what CI runs, in one command, and `--parity`
  fails when `ci.yml` grows a step it does not cover. `scripts/test_gate.sh`
  proves the gate can fail. Why, and why one-directionally:
  `docs/superpowers/specs/2026-12-02-dev-gates-design.md`.
- The end-to-end acceptance suite (real CLI, HTTP, both SDKs, MCP stdio) is now a
  gate step and a CI step; it previously ran only by hand.
- `scripts/n8n_live_gate.py` runs the seven n8n claims against a throwaway
  container and bridge, and CI has a `live` job running the same command.
  `scripts/n8n_claims_workflows.py` generates the three workflows the claims
  test drives, which were previously built in the editor and never committed.
- `scripts/n8n_runtime_benchmark.py --container` measures the token claim with a
  real model. The host npm n8n has no built `sqlite3` bindings, so every sqlite
  command hangs; this was why the benchmark had gone unrun.
- Measured 2026-12-02: 10 iterations, 10 calls / 4,520 tokens → **1 call / 452
  tokens (90.0%)**, both arms 10 real actions and 10 passing checks. Receipt:
  `docs/evidence/n8n-live-model-2026-12-02.json`. One real action ran 121.15 s
  under the 121 s deadline proof (`docs/evidence/long-deadline-2026-12-02.json`).

### Docs
- `docs/n8n-live-gate.md`: requirements, the seven claims, env vars, and every
  n8n trap that cost time. `docs/evidence/`: index naming the command behind each
  receipt, and saying so when a file was assembled by hand.


### Fixed
- Input-binding preflight budgets JSON bytes incrementally, before copying
  selected values, and rejects excessive call counts before expansion. Repeated
  selectors cannot allocate an oversized resolved tree before being refused.
- MCP executable stdout stays strictly JSON-RPC through EOF; setup failures go
  to stderr rather than emitting a non-protocol CLI object. Acceptance now rejects
  extra, duplicate, missing or non-JSON-RPC frames instead of filtering them out.
- Explicit undo still works after original action/check tools are removed from
  the registry, while preflighting every current undo role and bound input.
- Failed tool receipts retain bounded stdout, a stderr tail, parsed failure JSON
  where available, and actual exit codes. Truncation never becomes verification.
- HTTP/SDK/n8n inspection is read-only via `POST /inspect`; missing records
  return null (n8n wraps the result as `{record: ...}`).
- n8n processes every input item with its own payload and preserves item links.
- Near-match proposals and approvals require current fingerprints, an active
  index, a successful verification receipt, and no later failed/interrupted or
  undone execution. Failed and superseded records cannot be reused as candidates.

## 0.3.0 — Apache-2.0 open core

### Added
- **MCP stdio server** (`replant mcp`): 7 tools over JSON-RPC 2.0.
- **Near-match review queue**: exact misses propose up to three candidates with
  the same context and token similarity ≥ 0.80; nothing executes until
  `approve`. `reject` suppresses a candidate for that request.
- **Compensation and explicit undo**: recipes may declare `undo` tools; they run
  in reverse after a failed check, or on `undo <record-id>`. Replay stays blocked
  after an undo until a new record.
- **n8n community node** (`n8n-nodes-replant/`): run, record, inspect, stats,
  approve, reject, undo; credential with health check.
- **Python SDK** (stdlib) and **TypeScript SDK** (JS + `.d.ts`, no build step).
- **LangChain, CrewAI and AutoGen adapters** (optional, lazy imports).
- HTTP bridge routes for `/approve`, `/reject`, `/undo`, `/stats`.

### Changed
- **Relicensed the core to Apache-2.0.** v0.1.x and v0.2.0 remain BSL-1.1; this
  release and later are Apache-2.0.
- `BTreeSet`-based token similarity for review; no embeddings, no semantic
  model, no auto-replay.
- Receipts gain `candidates`; stats gain review/reject/undo counters.
- Test suite: 54 Rust tests plus Node and Python SDK/node tests.

### Safety
- Review approval re-executes actions and checks; it does not trust the candidate.
- Compensation is best-effort and operator-declared, not a transaction.
- Cross-context approval is refused; policy/engine fingerprints still apply.

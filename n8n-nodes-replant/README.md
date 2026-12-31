# n8n-nodes-replant

Community node for the Replant HTTP bridge (`POST /run|/record|/rerecord|/inspect|/approve|/reject|/undo`, `GET /stats`, auth by bearer token).

## Install

For a self-hosted n8n with community nodes enabled:

```sh
mkdir -p ~/.n8n/custom && cd ~/.n8n/custom
npm install /path/to/n8n-nodes-replant
```

Restart n8n. The **Replant** node appears in the node panel. This package has no
runtime dependencies.

Package metadata points n8n to the node and credential classes; Apache-2.0 licence included.

## Credentials

Create a **Replant API** credential:

- **Base URL** — bridge address, e.g. `http://172.17.0.1:8799`
- **Bearer Token** — the bridge token

The credential test calls `GET /healthz`.

## Operations

| Operation | Endpoint | Payload |
|---|---|---|
| Run | `POST /run` | `{prompt,input,context}` |
| Record | `POST /record` | `{request,recipe,trace}` |
| Re-record (Repeat Effects) | `POST /rerecord` | `{id}` |
| Inspect | `POST /inspect` | `{prompt,input,context}` |
| Stats | `GET /stats` | — |
| Approve Near-Match | `POST /approve` | `{request,candidate}` |
| Reject Near-Match | `POST /reject` | `{request,candidate}` |
| Undo | `POST /undo` | `{id}` |

Notes:
- `Inspect` is read-only lookup (no execution). Response wrapped as `{record: ...}` by this node for stable n8n item JSON.
- `Re-record` is explicit and repeats real effects. Never auto-wire stale/timeout to it.
- `Stats` requires no payload body.
- `Approve/Reject` require both `request` and `candidate` (candidate record id).

Route `status: miss` to your planner and then Record. Route `review` to a human
or policy step; never auto-approve. Route `stale` to an operator to inspect the
stored template/id and authorize any repeated effects. Re-record is explicit;
never automatically connect `stale` to it. `blocked`/`failed` stop the workflow.

Set **Request Timeout (Milliseconds)** above the entire authorized recipe's
expected duration (default 30,000; accepted range 1..86,400,000). For a single
30-minute tool plus overhead, 1,860,000 is an example; multiple long tools may
require more. The operator-owned registry separately limits each tool to
30 minutes. Timeout/disconnect does not prove that effects were cancelled.
Inspect the journal and real state before retrying; retries are not automatic.

Each input item produces one linked output item; payload expressions are
evaluated per item. Inspect never executes a recipe and returns
`{record: <stored record or null>}`. Inspection requires the updated HTTP bridge;
older bridges return 404, not a fallback to execution.

## Example workflows (credential-free templates)

In `examples/`:

- `replant-verified-counter.json` — manually triggered run→record loop for an isolated synthetic counter registry.
- `replant-review-routing.json` — routes `succeeded/miss/review/stale` to explicit manual branches (no auto-approve, no auto-rerecord).

Templates use built-in HTTP Request nodes. Replace URL placeholders and use a Header Auth credential instead of storing a token in the workflow. Live import and execution of these exact templates remain to be verified. For the community node itself, create a **Replant API** credential and start manually with **Stats**, which does not execute recipes.

## Test

```sh
node --test test/node.test.js
```

The tests mock `this.helpers.httpRequest`; they do not run n8n itself.

`REPLANT_BIN=/absolute/path/to/replant npm run test:bridge` exercises the node class against a real loopback Replant process, with a temporary store and independent counter check. Run from a source checkout with Python 3 and Node.js 18+. This test uses a small n8n API shim; the separate n8n runtime and Creator Portal checks still apply.

## Verification / provenance notes

- Package content is inspectable (`npm pack --dry-run`).
- Runtime behavior of the HTTP bridge is covered by repo-level gates/tests (`scripts/n8n_live_gate.py`, `scripts/n8n_runtime_benchmark.py`, Rust server tests) — run from repo root; this package test is unit-level only. Physis engine ingestion/query/verification is a separate API, not exposed by this Replant node.
- n8n verified-community submission requires GitHub Actions publish + npm provenance and Creator Portal submission (see official n8n docs). Not done here.
- No affiliation/partnership claim is made by this repo. Official n8n program sources (checked 2026-12-30): Affiliate https://n8n.io/affiliates/ (application via PartnerStack), Partners https://n8n.io/partners/.

## Limits

No automatic retries, rollback, or exactly-once behavior. Items execute
sequentially; if a later item fails, earlier effects remain. The bridge must be
reachable from the n8n container; see `examples/n8n/README.md` for the
container-to-host networking caveat.

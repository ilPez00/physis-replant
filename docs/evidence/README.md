# Evidence index

Machine-readable receipts for claims the README makes. Each file is produced by
a command, not written by hand; the command is named in the file or below it.

| file | produced by | claim it backs |
|---|---|---|
| [`long-deadline-2026-12-02.json`](long-deadline-2026-12-02.json) | `scripts/issue1_acceptance.py --long-timeout-proof` (also `scripts/gate.sh --long`) | one real action ran **121.15 s**, past the former 120 s cap, and its independent check passed. 9 checks green. |
| [`n8n-live-2026-12-02.json`](n8n-live-2026-12-02.json) | n8n 3.4.1 container webhook → `replant serve` bridge → real counter tool | **1 `record` + 4 `replay`, counter 0→5.** Replay re-executed the action and the check; no cached side effect. Model-free path: no LLM planner inside n8n. |
| [`../verification-2026-12-02.md`](../verification-2026-12-02.md) | `scripts/gate.sh --report` | 10 steps PASS, 38 s, at a named commit. |

## How to reproduce

```sh
scripts/gate.sh              # includes the acceptance suite (1 s)
scripts/gate.sh --long       # + the 121 s long-deadline proof
```

The n8n run needs a container and is not part of the gate. What it did:

```sh
docker run -d --name n8n-live --network host \
  -e DB_TYPE=sqlite -e DB_SQLITE_DATABASE=/shared/db.sqlite \
  -e N8N_USER_FOLDER=/shared/n8n -v /tmp/n8n-shared:/shared n8nio/n8n:latest

# host `n8n` npm install is missing the sqlite3 module, so drive the container's CLI:
docker exec -i -u node n8n-live n8n import:workflow --input=/shared/flow.json

replant serve --bind 127.0.0.1:8799 --store /tmp/n8nclaims/state \
  --tools /tmp/n8nclaims/tools.json --token-file /tmp/n8nclaims/token

curl -X POST http://127.0.0.1:5678/webhook/replant-claims \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"increment in n8n","input":{"amount":1},"context":{"workflow":"claims-live"}}'
```

Two gotchas that cost time and are not documented upstream:

- the host `n8n` CLI (2.50.5) retries `DB_TYPE=sqlite` forever because the npm
  install lacks `sqlite3`; the container's own CLI works.
- n8n 3.x will not register a production webhook for an imported workflow until
  the node has a `webhookId` **and** the workflow has been published
  (`n8n publish:workflow`). An `active` row in the DB is not enough.

# Evidence index

Machine-readable receipts for claims the README makes. Each file is produced by
a command, not written by hand; the command is named in the file or below it.
Where that is not true it says so in the row — a hand-assembled summary that does
not admit it is worse than no receipt, because it looks like machine output.

The strongest receipts are `n8n-live-gate-2026-12-02.json` and
`n8n-live-model-2026-12-02.json`: both are the harness's own `report.json`,
written by the process that ran the claims, and both are reproducible with one
command. `n8n-live-model-2026-12-10.json` is the same kind of file, re-measured
on a later host/commit; `n8n-model-100-iterations-2026-12-10.log` is weaker on
purpose — it is stdout, not the report — and says so in its row.

| file | produced by | claim it backs |
|---|---|---|
| [`long-deadline-2026-12-02.json`](long-deadline-2026-12-02.json) | `scripts/issue1_acceptance.py --long-timeout-proof` (also `scripts/gate.sh --long`) | one real action ran **121.15 s**, past the former 120 s cap, and its independent check passed. 9 checks green. |
| [`n8n-live-2026-12-02.json`](n8n-live-2026-12-02.json) | **assembled by hand** from 5 curl responses against a container + host bridge; no harness wrote it | **1 `record` + 4 `replay`, counter 0→5.** Superseded by `n8n-live-gate-2026-12-02.json`, which asserts the same loop through a script. Kept because it is honest about its weaker provenance. |
| [`n8n-claims-test-2026-12-02.json`](n8n-claims-test-2026-12-02.json) | `scripts/n8n_claims_test.py` against the deployed `replant-bridge` unit | all **7 claims pass** through real n8n webhooks: record-then-4-replays, survives bridge restart, changed context/input miss, implementation drift invalidates and restore replays, failed check blocks then explicit re-record recovers, stats measured (120 records / 136 replays). |
| [`n8n-live-gate-2026-12-02.json`](n8n-live-gate-2026-12-02.json) | `scripts/gate.sh --live` / `scripts/n8n_live_gate.py`, isolated container | the same **7 claims** from a throwaway container + ephemeral bridge, no shared state touched, container removed afterwards. This is the repeatable form: one command, and CI runs it as a separate `live` job. |
| [`n8n-live-model-2026-12-02.json`](n8n-live-model-2026-12-02.json) | `scripts/gate.sh --model` (real model inside n8n) | **10 iterations: 10 calls / 4,520 tokens → 1 call / 452 tokens, 90.0% saved**, both arms 10 real actions + 10 checks. Reproduces the README's headline row on current content. |
| [`n8n-live-model-2026-12-10.json`](n8n-live-model-2026-12-10.json) | `scripts/n8n_runtime_benchmark.py --iterations 10 --directory … --host 127.0.0.1 --container n8nio/n8n:latest` at commit `138b965`, same harness the `--model` gate step runs, but with the scratch directory kept so `report.json` survives | **the same measurement a week later: 10 calls / 4,520 → 1 call / 452 tokens, 90.0%**, both arms 10 actions + 10 checks. Numbers identical to the 12-02 receipt; this is a second run, not a second claim. |
| [`n8n-model-100-iterations-2026-12-10.log`](n8n-model-100-iterations-2026-12-10.log) | **raw stdout** of the script above at `--iterations 100`: two JSON lines, one per arm (`usages`/`operations` omitted). The harness `report.json` was deleted when its scratch directory was cleaned up, so this is a stdout capture and not a full report — it is committed because it is still machine output, not a hand-assembled summary | the saving grows with the loop: **100 calls / 45,200 tokens → 1 call / 452 tokens, 99.0%**, both arms 100 actions + 100 checks. Cost in wall time: baseline 700.6 s, replant 17.6 s. |
| [`../verification-2026-12-02.md`](../verification-2026-12-02.md) | `scripts/gate.sh --report` | 10 steps PASS, 43 s, at commit `a4892df`. Timings vary per host and load; the commit and step list are the stable part. |
| [`../verification-2026-12-10.md`](../verification-2026-12-10.md) | `scripts/gate.sh --model --report` on `omo` | **11 steps PASS, 112 s**, at commit `a2f9a1c`, 92 Rust test functions. This is the flag itself: `n8n-model` ran as a gate step (`PASS`, 59 s) and measured **10 calls / 4,520 → 1 call / 452 tokens, 90.0%** again, both arms 10 actions + 10 checks — a third run of the same numbers, this one invoked through `--model` rather than by hand. The first ten steps are the ones CI runs, so `fmt`, `test`, `release-build`, `scanner`, `benchmark`, `acceptance`, both SDKs and the n8n node all passed on the same tree. |

## How to reproduce

```sh
scripts/gate.sh              # includes the acceptance suite (1 s)
scripts/gate.sh --live       # + the 7 n8n claims in a throwaway container
scripts/gate.sh --long       # + the 121 s long-deadline proof
REPLANT_LLM_URL=http://127.0.0.1:8088/v1/chat/completions \
  scripts/gate.sh --model    # + the 10-iteration token measurement (needs a model API)
```

Requirements and traps for the live run: [`../n8n-live-gate.md`](../n8n-live-gate.md).

The n8n runs are not in the default gate because they need docker and cost a
container boot; `--live` covers the isolated path, and CI runs the same command
as a separate `live` job. The table below describes the earlier by-hand run
against the deployed bridge, kept because it is the one that leaves state behind.

```sh
docker run -d --name n8n-live --network host \
  -e DB_TYPE=sqlite -e DB_SQLITE_DATABASE=/shared/db.sqlite \
  -e N8N_USER_FOLDER=/shared/n8n -v /tmp/n8n-shared:/shared n8nio/n8n:latest

# host `n8n` npm install is missing the sqlite3 module, so drive the container's CLI:
python3 scripts/n8n_claims_workflows.py \
  --bridge http://172.17.0.1:8798 --token "$(cat ~/.replant-n8n/token)" --out /tmp/flows
docker exec -i -u node n8n-live n8n import:workflow --separate --input=/shared
docker exec -i -u node n8n-live n8n publish:workflow --id=<id>   # per workflow
docker restart n8n-live   # publish only takes effect on restart

# the deployed bridge the claims test restarts:
systemctl --user restart replant-bridge    # binds 172.17.0.1:8798

REPLANT_BIN=~/dev/physis-replant/target/release/replant \
  python3 scripts/n8n_claims_test.py
```

`scripts/n8n_claims_workflows.py` generates the three workflows the claims test
drives. They were previously built by hand in the n8n editor and never
committed, so "run the claims test" started with clicking.

Three gotchas that cost real time and are not documented upstream:

- the host `n8n` CLI (2.50.5) retries `DB_TYPE=sqlite` forever because the npm
  install lacks `sqlite3`; the container's own CLI works.
- n8n 3.x will not register a production webhook for an imported workflow until
  the node has a `webhookId` **and** the workflow has been published, then the
  process restarted. An `active` row in the DB is not enough, and stale
  `webhook_entity` rows from deleted workflows silently block publishing with
  "There is a conflict with one of the webhooks".
- a leftover `~/.replant-n8n/counter/fail` marker makes every later `verify`
  report `ok:false`; the counter fixture never deletes it.

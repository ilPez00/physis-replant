# Live n8n gate

The claims in the README about n8n are checked against a **real n8n**, not a
mock. One command does the whole thing and cleans up after itself:

```sh
scripts/gate.sh --live          # everything the normal gate runs, plus the live run
scripts/n8n_live_gate.py --binary target/release/replant --out /tmp/n8n-$(date +%s)
```

Exit 0 = every claim passed. Exit 1 = a claim failed (`report.json` names it).
Exit 2 = the harness could not start (no docker, no binary).

## What it needs

| requirement | why | check |
|---|---|---|
| `docker` on PATH, daemon reachable | runs n8n in a throwaway container | `docker ps` |
| `n8nio/n8n:latest` image | the n8n under test, pulled once | `docker images \| grep n8n` |
| `target/release/replant` | the bridge and CLI under test | `cargo build --locked --release` |
| free TCP port | the bridge binds an ephemeral port on 127.0.0.1 | automatic |
| free port 5678 on the host | n8n runs with `--network host` so its HTTP nodes can reach the bridge | `ss -ltn \| grep 5678` |
| the container may write its mount | it runs as `--user $(id -u):$(id -g)`, not the image's uid 1000 | automatic |

The image is ~1.3 GB. First run pulls it; afterwards it is cached:

```sh
docker pull n8nio/n8n:latest
```

## What it does, in order

1. Creates a private `--out` directory (mode 0700) with its own tools registry,
   tool implementation copy, counter, and store. Nothing outside it is written.
2. Starts n8n in a uniquely named container (`replant-live-<random>`) with
   `--network host` and a fresh sqlite DB under `<out>/shared`.
3. Starts `replant serve` on a random loopback port with a random bearer token.
4. Generates the three claim workflows with `scripts/n8n_claims_workflows.py`,
   imports them, publishes each one, activates it, then restarts the container so
   the webhooks register.
5. Waits until all three webhook paths answer a POST (GET always 404s — see
   below).
6. Runs `scripts/n8n_claims_test.py`, which asserts the seven claims.
7. Tears down: removes the container, stops both bridge processes. Runs even on
   failure, so a red run leaves no container behind.

## The live-model measurement (`--model`)

The claims above use a fixture planner, so they prove the replay loop and prove
nothing about tokens. `--model` runs the headline claim with a real model:

```sh
REPLANT_LLM_URL=http://<host>:8088/v1/chat/completions \
REPLANT_LLM_MODEL=<model> REPLANT_LLM_MAX_TOKENS=900 \
scripts/gate.sh --model
```

It executes `scripts/n8n_runtime_benchmark.py --iterations 10` against two
workflows, baseline and replant, both starting cold, and asserts:

- baseline: 10 LLM calls, 10 actions, 10 checks, every operation `record`;
- replant: **1** LLM call, 10 actions, 10 checks, operations `record` + 9 `replay`;
- both arms move the real counter by 10 and every check passes;
- every model response carries `usage` with positive integers.

Measured on pansa 2026-12-02 with `gemma4-e2b-heretic-Q4_K_M` (omo's GPU):

| iterations | baseline | replant | tokens saved |
|---:|---|---|---:|
| 3 | 3 calls, 1356 tok | 1 call, 452 tok | 66.7% |
| 10 | 10 calls, 4520 tok | 1 call, 452 tok | **90.0%** |

Receipt: [`evidence/n8n-live-model-2026-12-02.json`](evidence/n8n-live-model-2026-12-02.json).
The 10-iteration row reproduces the number already claimed in the README
(4,520 → 452), on current `main` content, so the table is not stale.

Two reasons it is opt-in and not in CI: it needs a model endpoint (no key or a
dead endpoint fails the gate for reasons unrelated to the repo), and 10 real
inference calls cost wall clock and possibly money. Pair it with `--live` when
reporting a release.

### Why it needs `--container` on this host

The host `npx n8n` (2.50.5) never built its `sqlite3` native bindings:

```
$ node -e "require('sqlite3')"
Error: Could not locate the bindings file.
```

so every `n8n` command that touches sqlite (import, execute, list) retries the
initial database connection and hangs — measured at 7 min before failing. The
benchmark passes `--container n8nio/n8n:latest`, which runs the CLI in the image
where the bindings exist. That container must have **no n8n server** in it:
`n8n execute` starts its own task broker on port 5679 and dies with "port 5679 is
already in use" if a server holds it, which is why the harness starts the
container with `--entrypoint tail -f /dev/null` (`exec rc 137` was this).

## The seven claims
| claim | what is actually asserted |
|---|---|
| one planner call, four replays, five real actions | operations are exactly `record, replay×4`, counter moves +5, `provider_calls: 0` |
| recipe survives bridge restart | the bridge process is killed and restarted, the next request replays from the same store |
| changed context misses | same prompt+input, different `context` → `miss`, counter unchanged |
| changed input misses | same context, `amount: 2` → `miss`, counter unchanged |
| implementation drift goes stale | appending a comment to the tool file → `stale` with the stored template, **zero effects**; restoring it replays |
| failed check blocks, re-record recovers | a failing check → `failed`; the next run is `blocked` with no effects; explicit re-record succeeds then replays |
| stats are measured | `verified_records`/`verified_replays`/`failures`/`blocked` come from the journal |

## Environment

`n8n_claims_test.py` takes these; the harness sets all of them:

| variable | default | note |
|---|---|---|
| `REPLANT_N8N_WEBHOOK` | `http://127.0.0.1:5678/webhook` | n8n base |
| `REPLANT_COUNTER` | `~/.replant-n8n/counter/counter` | the counter **file**, not its directory |
| `REPLANT_TOOLS` | `~/.replant-n8n/tools.py` | the tool **implementation**; the drift claim appends to this file |
| `REPLANT_STORE` | `~/.replant-n8n/state` | bridge state directory |
| `REPLANT_BIN` | `target/release/replant` | used for `stats` |
| `REPLANT_RESTART_CMD` | `systemctl --user restart replant-bridge` | must restart the bridge **keeping its store** |
| `REPLANT_N8N_IMAGE` | `n8nio/n8n:latest` | image override |

## Running it against the deployed bridge instead

If you want to exercise the long-lived `replant-bridge` unit rather than an
ephemeral one, import the flows yourself and leave `REPLANT_RESTART_CMD` at its
default:

```sh
python3 scripts/n8n_claims_workflows.py \
  --bridge http://172.17.0.1:8798 --token "$(cat ~/.replant-n8n/token)" --out /tmp/flows
# import + publish + activate each, restart n8n, then:
REPLANT_BIN=target/release/replant python3 scripts/n8n_claims_test.py
```

That path mutates the real store (it is where the 120-record/136-replay stats
came from). The harness path does not.

## Traps this cost real time to find

Each one is a reason the harness exists rather than a hand-run checklist:

- **GET on a registered webhook is 404.** n8n registers these paths for POST
  only, so a health probe must POST. A GET probe waits forever and looks like
  "the workflow never activated".
- **`active = 1` in sqlite is not enough.** n8n 3.x needs
  `publish:workflow` **and** a container restart before the path is registered.
- **A webhook node without `webhookId` never registers.** Imported JSON without
  it is accepted silently.
- **Stale `webhook_entity` rows block publishing** with
  `There is a conflict with one of the webhooks`. Deleting workflows does not
  clear them; the harness uses a fresh database every run instead.
- **The host `n8n` npm CLI hangs on `DB_TYPE=sqlite`** (missing `sqlite3`
  module, retries forever). Drive the container's CLI:
  `docker exec -i -u node <name> n8n ...`.
- **`409`/`422` are not errors.** They are the safety contract (`blocked`,
  `failed`), so both HTTP nodes set `neverError`, and the test asserts on the
  receipt body.
- **A one-rule switch silently drops the miss item.** The loop flow needs
  explicit `succeeded` and `miss` rules.
- **At the record node `$json` is the run receipt**, not the request body; the
  request must be read back from the webhook item.
- **A container that cannot write its mount never becomes healthy, and says so
  only in `docker logs`.** The image runs as uid 1000. On a dev box that usually
  matches the host user, so the bind mount is writable and the bug is invisible;
  on CI it does not, and n8n dies with `EACCES ... mkdir /shared/n8n/.n8n` at
  boot, which reads as "slow start". The harness runs the container as the host
  uid (`--user $(id -u):$(id -g)`) and records container state plus the last 40
  log lines if the health probe ever times out.
- **The counter fixture needs `counter` to pre-exist** and leaves a `fail`
  marker behind when a run dies mid-flight, after which every later `verify`
  reports `ok:false`.

# Docs index

Read in this order when picking the project up.

| start here | what it answers |
|---|---|
| [`../README.md`](../README.md) | what replant is, how it works, the measured numbers |
| [`ops-recipes.md`](ops-recipes.md) | how to operate it: failure evidence, long deadlines, `stale` vs `miss`, multi-role registries, input bindings |
| [`n8n-live-gate.md`](n8n-live-gate.md) | how to run the live n8n claims and the live-model measurement, and every trap that costs time |

## Verification

| file | produced by | what it records |
|---|---|---|
| [`verification-2026-12-02.md`](verification-2026-12-02.md) | `scripts/gate.sh --report` | the current gate run: 10 steps, commit, timings |
| [`evidence/README.md`](evidence/README.md) | — | index of claim receipts, each naming its command |
| [`verification-2026-11-12.md`](verification-2026-11-12.md) | issue #1 work | the ops-hardening run and the three defects it found |
| [`verification-2026-11-05.md`](verification-2026-11-05.md), [`verification-2026-11-04.md`](verification-2026-11-04.md) | v0.3 work | earlier runs, kept with their dates |

The 2026-11-06 fault-injection preregistration and its study were removed from
`main` before this branch; the experiment and its limits survive in the git
history at `5c92e4f`, not as a live document.

## n8n and the token measurement

| file | what it is |
|---|---|
| [`n8n-runtime-2026-11-05.md`](n8n-runtime-2026-11-05.md) + [`.json`](n8n-runtime-2026-11-05.json) | the original live-model run (n8n 2.46.5) behind the 99% table |
| [`walkthrough-n8n-2026-11-21.md`](walkthrough-n8n-2026-11-21.md) | a step-by-step walkthrough of one record→replay loop |
| [`../examples/n8n/README.md`](../examples/n8n/README.md) | importing the workflow, the HTTP bridge, the tunnel workaround |

## Audits and prospects

| file | what it is |
|---|---|
| [`automation-audit.md`](automation-audit.md) | the read-only scanner: what it accepts, what a receipt does and does not attest |
| [`prospects-2026-11-05.md`](prospects-2026-11-05.md) | public collaborator routes; no outreach is automated |

## Plans and designs

`superpowers/plans/` and `superpowers/specs/` are dated pairs: a spec states the
contract, a plan states the order of work. The newest pair,
[`plans/2026-12-02-dev-gates.md`](superpowers/plans/2026-12-02-dev-gates.md) and
[`specs/2026-12-02-dev-gates-design.md`](superpowers/specs/2026-12-02-dev-gates-design.md),
covers the gate work and explains why "green" was not checkable before it.

Convention: a plan is written when the work is planned. When work lands that had
no plan, the plan is written then and says so — a back-dated plan that pretends
to be a forecast is worse than no plan.

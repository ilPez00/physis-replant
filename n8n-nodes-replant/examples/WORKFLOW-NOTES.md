# Example workflow notes

These are n8n workflow templates (credential-free placeholders; live import not yet tested).

## replant-verified-counter.json
- literal demo request/recipe (no expressions except routing field reads)
- replace `<BRIDGE_URL>` and `<REPLANT_TOKEN>`
- manual trigger → run → record on miss. Use only a disposable bridge store and the synthetic counter registry, not a production registry.

## replant-review-routing.json
- routes run status to manual branches:
  - `succeeded` -> done
  - `miss` -> planner+record (manual)
  - `review` -> human review (never auto-approve)
  - `stale` -> operator inspect (never auto-rerecord)
- safe default: no automatic side-effect replay on stale

## Import
n8n UI: Workflows -> Import from File. Use n8n's Header Auth credential in place of literal token placeholders. Do not paste credentials into shared workflow JSON. Run manually on the isolated fixture bridge.

## Provenance
Derived from repo examples/docs; not executed against a live n8n instance in this task.

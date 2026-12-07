# Governed maturity + expiry — plan (2026-12-07)

Written before the work (the convention in `docs/README.md`: a plan is
written when the work is planned, and says so when it is not).

## Contract

A verified record is not a permanent permission slip (Programme D):
promotion must be earned by repeated independently-verified success,
and aged-out verifications must refuse at lookup.

1. **Derived maturity, never stored.** From the receipt journal,
   consecutive successful `replay` receipts for a record's
   (key, recipe_hash) since the last failed replay give the tier:
   `observed` (0–2), `supported` (≥3), `accepted` (≥10). Lookup and
   replay receipts carry it as `maturity`.
2. **Expiry at lookup.** `LearnedRecord.expires_at` (millis). `record`
   accepts optional `ttl_ms`: absent = 90-day default, `0` = never.
   `approve`/`rerecord` refresh with the default. A lookup past expiry
   refuses as `stale` with `expired: true` and a re-record reason —
   before any execution. Records predating expiry never expire.
3. **Stats surface.** `expired_lookups` (journal), `records_supported`,
   `records_accepted`, `records_expired` (current index).

Out of scope (later slices): input-range guards, capability scopes,
promotion verbs for the compiled-rule lane, automatic re-derivation.
The C1 activation NO-GO is preserved: nothing here auto-promotes
without verified replays, and expiry only ever refuses.

## Gate

`scripts/gate.sh --fast` on the build host; new CLI integration tests in
`tests/governed.rs` (maturity after 3 verified replays; ttl expiry
refusal + stats), unit tests for the streak rule and legacy-record
serde in `src/workflow.rs`.

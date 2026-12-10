# Gate run 2026-12-10T09:07:59+01:00

Produced by `scripts/gate.sh --report` on `omo`, rust rustc 1.100.0 (0ef1bc386 2026-11-09),
at commit `2b0e60443321b88e7a9013f53b69d52745540607` (`main`).
Step commands are the ones in `.github/workflows/ci.yml`; timings are wall clock.

- Rust `#[test]` functions in tree: 92
- Steps: 10, total 38s

| step | verdict | seconds |
|---|---|---|
| fmt | PASS | 0 |
| test | PASS | 24 |
| release-build | PASS | 0 |
| scanner | PASS | 8 |
| benchmark | PASS | 2 |
| acceptance | PASS | 2 |
| python-sdk | PASS | 1 |
| ts-sdk | PASS | 0 |
| ts-typecheck | PASS | 1 |
| n8n-node | PASS | 0 |

Full step output: `.gate/last.log` (not committed).

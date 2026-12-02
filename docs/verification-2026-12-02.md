# Gate run 2026-12-02T17:45:59+01:00

Produced by `scripts/gate.sh --report` on `pansa`, rust rustc 1.100.0 (0ef1bc386 2026-11-09),
at commit `bc3d3d93bef7450e1160978b80bfa765aa1d4f07` (`feat/dev-gates`).
Step commands are the ones in `.github/workflows/ci.yml`; timings are wall clock.

- Rust `#[test]` functions in tree: 82
- Steps: 10, total 47s

| step | verdict | seconds |
|---|---|---|
| fmt | PASS | 0 |
| test | PASS | 28 |
| release-build | PASS | 0 |
| scanner | PASS | 9 |
| benchmark | PASS | 2 |
| acceptance | PASS | 2 |
| python-sdk | PASS | 1 |
| ts-sdk | PASS | 0 |
| ts-typecheck | PASS | 5 |
| n8n-node | PASS | 0 |

Full step output: `.gate/last.log` (not committed).

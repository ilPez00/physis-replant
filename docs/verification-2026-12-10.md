# Gate run 2026-12-10T09:35:49+01:00

Produced by `scripts/gate.sh --report` on `omo`, rust rustc 1.100.0 (0ef1bc386 2026-11-09),
at commit `a2f9a1cfe59e0bc3ea2122c5e0881517c198f4ac` (`main`).
Step commands are the ones in `.github/workflows/ci.yml`; timings are wall clock.

- Rust `#[test]` functions in tree: 92
- Steps: 11, total 112s

| step | verdict | seconds |
|---|---|---|
| fmt | PASS | 0 |
| test | PASS | 31 |
| release-build | PASS | 7 |
| scanner | PASS | 8 |
| benchmark | PASS | 2 |
| acceptance | PASS | 2 |
| python-sdk | PASS | 1 |
| ts-sdk | PASS | 0 |
| ts-typecheck | PASS | 2 |
| n8n-node | PASS | 0 |
| n8n-model | PASS | 59 |

Full step output: `.gate/last.log` (not committed).

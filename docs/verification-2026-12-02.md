# Gate run 2026-12-02T12:24:33+01:00

Produced by `scripts/gate.sh --report` on `pansa`, rust rustc 1.100.0 (0ef1bc386 2026-11-09),
at commit `a4892dfc50599bf1cdf38f0b9ecb475951f4f8dd` (`feat/dev-gates`).
Step commands are the ones in `.github/workflows/ci.yml`; timings are wall clock.

- Rust `#[test]` functions in tree: 82
- Steps: 10, total 43s

| step | verdict | seconds |
|---|---|---|
| fmt | PASS | 0 |
| test | PASS | 27 |
| release-build | PASS | 0 |
| scanner | PASS | 8 |
| benchmark | PASS | 3 |
| acceptance | PASS | 1 |
| python-sdk | PASS | 1 |
| ts-sdk | PASS | 0 |
| ts-typecheck | PASS | 2 |
| n8n-node | PASS | 1 |

Full step output: `.gate/last.log` (not committed).

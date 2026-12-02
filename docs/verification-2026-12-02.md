# Gate run 2026-12-02T08:02:53+01:00

Produced by `scripts/gate.sh --report` on `pansa`, rust rustc 1.100.0 (0ef1bc386 2026-11-09),
at commit `ec9ccef0135c05434aede49d1310873e3a056e00` (`feat/dev-gates`).
Step commands are the ones in `.github/workflows/ci.yml`; timings are wall clock.

- Rust `#[test]` functions in tree: 82
- Steps: 9, total 57s

| step | verdict | seconds |
|---|---|---|
| fmt | PASS | |
| test | PASS | |
| release-build | PASS | |
| scanner | PASS | |
| benchmark | PASS | |
| python-sdk | PASS | |
| ts-sdk | PASS | |
| ts-typecheck | PASS | |
| n8n-node | PASS | |

Full step output: `.gate/last.log` (not committed).

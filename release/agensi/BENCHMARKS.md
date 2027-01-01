# When does reuse pay?

`python3 -I -B scripts/lite_demo.py` from repository root. Single Linux CPython 3.14.10 run, 1,000 already parsed rows, ten groups. Both implementations compute and cross-check each result, then compare with a known answer. Total milliseconds, no file I/O in this table.

| Runs | Checked fixed script | Replant transform + check |
|---:|---:|---:|
|1|0.264|0.514|
|10|2.439|4.747|
|100|24.182|45.546|

Fixed script won on CPU. Keep it when it already does the job. Replant adds a portable recipe, approval preview and replay evidence for people without a maintained script. Five fresh Python invocations, two data rows, synthetic approval and local readback: 0.210 s excluding agent time, script extraction and user approval. `timings.json` contains the run; `demo.cast` captures argv and actual stdout with completion timestamps. Zero planner calls inside this runner. Replanning, stored prompts, end-to-end agent tokens, monetary cost, n8n and break-even not measured here. No savings claim.

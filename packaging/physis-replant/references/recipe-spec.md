# Contract v1

`create OP COLUMN...` prints canonical JSON. The operation defines objective and typed result. All fields required, no extensions. The ordered steps depend on the previous step. `validate RECIPE` or `inspect RECIPE` checks shape and returns the recipe ID (SHA-256 of compact, key-sorted ASCII JSON). `compare OLD NEW` lists changed contract fields; differences refuse automatic reuse.

`bind|dry-run|execute|verify|benchmark RECIPE INPUT [SECOND] OUTPUT [--to target,names]` uses simple local filenames: recipe/output .json and inputs .csv. Use letters, digits, hyphens and underscores; start alphanumeric. Bind and preview run checks without writing. Execute alone requires `--approve PIN`. Benchmark measures only in-memory transform plus checks. Inputs: UTF-8 comma CSV, optional BOM, exact ordered lowercase headers, 1–16 distinct columns, printable nonempty trimmed fields. No embedded newlines. Output: JSON containing plan, pin and result. Keep units consistent.

* sum: two columns, string group and signed integer (≤15 digits); output key → integer. Use minor units for money.
* rename: unique id first, additional text fields. `--to` names all target keys in input order. Output array of objects.
* inventory: two `file,sha256` exports, simple basenames, lowercase 64-digit hex. Output changed names → [before,after], null for absence. Checks supplied manifests, not actual files.
* organize: one inventory. Output source → proposed extension folder / lowercase filename. No moves. Collisions refused.

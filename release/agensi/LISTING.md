# Physis Replant — Verified Workflow Reuse

**Solve once. Verify. Reuse.**

Turn recurring CSV work into reusable recipes. Preview the next run, catch changed assumptions and check the report against its inputs.

Last month your agent grouped a sales export by region. This month the column says dollars instead of cents. Replant stops before writing, tells you the header changed and lets you decide what the new numbers mean. If the file fits, approve one local JSON report. Replant checks every regional total and the grand total, then returns a digest you can compare later.

Try it with:

* Monthly reporting: “Use last month's recipe on this export, then verify every group.”
* Migration: “Rename these columns and check every identifier and value survived.”
* Release review: “Compare two checksum inventories and list changed, added and removed entries.”

Eight synthetic examples passed in an isolated Linux test. A deliberately edited report that kept the same total failed verification. The local runner makes no model calls. Agent communication and planning still have their own costs.

**Requirements:** An agent able to execute a temporary Python 3.10+ script on POSIX with hard links. Tested on Linux. Use a private working folder with only authorized non-sensitive copies. No extra software installation, registration, network or tool purchases required by Replant.

**FAQ**

* Does it replay any conversation? Your agent maps a successful task onto one of four supported templates. Other tasks require fresh reasoning.
* Will it move my files? No. Organization produces a collision-checked proposal. It writes one new JSON report after approval and refuses existing destinations.
* Does it prove the data is correct? It checks the transformation against supplied inputs using a second calculation in the same script. It cannot certify source accuracy or who ran it.
* How large? UTF-8 CSV, up to 5,000 rows, 16 columns, 512 KiB per input and output. Integer units only for sums.

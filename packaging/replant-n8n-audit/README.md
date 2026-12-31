# Replant Free — local n8n workflow audit

Extract the ZIP into a directory named `replant-n8n-audit` on Linux x86_64 with glibc 2.39 or later (`getconf GNU_LIBC_VERSION`) and Python 3. From that directory, run `sha256sum -c MANIFEST.sha256`, then `chmod +x bin/replant` (some ZIP clients discard permissions). Run `python3 scripts/verify_example.py` to see a candidate and the loop-free control. `SKILL.md` gives the actual workflow scan command. This binary is not native Windows, macOS, ARM, or Alpine/musl. You can try the [browser preflight](https://ilpez00.github.io/physis-site/tools/replant-audit/) without it; the browser preflight does not produce Replant receipts or measure exported usage.

For project-local OpenCode, put this directory under `.opencode/skills/`. For Hermes, put it under the profile’s `skills/` directory, normally `~/.hermes/skills/`. Load `replant-n8n-audit` from that host or use the local shell instructions. A host that only receives `SKILL.md` cannot run the scan without the rest of the package.

The scanner recognizes selected n8n node types and supported execution data. It does not execute workflow nodes, see invoice costs or certify replay safety. Remove sensitive export data before using it. Share only reviewed report content, not the private working directory.

Separate [exact-repeat benchmark receipt](https://github.com/ilPez00/physis-replant/blob/2b0e604/docs/evidence/n8n-model-100-iterations-2026-12-10.log): 45,200 versus 452 measured tokens over 100 iterations in that specific experiment, with real actions and independent checks in both arms. These are not scan results, expected customer savings or a billing guarantee.

For a scoped assessment of one candidate: [discuss an implementation](mailto:gio@praxisweb.xyz?subject=Replant%20workflow%20assessment). Don't attach credentials or raw exports.

Scanner and executable source pin retained from the earlier package: [Physis Replant](https://github.com/ilPez00/physis-replant/tree/fa6f4d15efc6743d7a2c565121337124ca0c08bf). The executable is reused, not independently rebuilt from that revision. `MANIFEST.sha256` records this archive's exact file contents.

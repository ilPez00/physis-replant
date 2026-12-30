"""Run the packaged scanner and verify the fixture outcomes independently."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def require(condition, message):
    if not condition:
        raise SystemExit(message)


root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as temp:
    loop = root / "assets/workflow.json"
    control = Path(temp) / "loop-free.json"
    workflow = json.loads(loop.read_text())
    del workflow["connections"]["Draft category"]
    control.write_text(json.dumps(workflow))

    for arm, source, extras, count, status, tokens in (
        ("loop", loop, ["--executions", str(root / "assets/executions.json")], 1, "observed", 15),
        ("control", control, [], 0, "unknown", None),
    ):
        out = Path(temp) / arm
        subprocess.run([sys.executable, str(root / "scripts/scan_automation.py"),
                        "files", "--workflow", str(source), "--out", str(out),
                        "--replant", str(root / "bin/replant"), *extras],
                       check=True, stdout=subprocess.DEVNULL, timeout=30)
        report = (out / "report.json").read_bytes()
        digest = hashlib.sha256(report).hexdigest()
        latest = json.loads((out / "latest.json").read_text())
        require(latest["receipt"]["status"] == "succeeded", f"{arm}: scanner did not succeed")
        require(digest == latest["artifact_sha256"] == (out / "report.sha256").read_text(),
                f"{arm}: report checksum/receipt mismatch")
        findings = json.loads(report)["findings"]
        actual = (len(findings["workflows"][0]["loop_candidates"]), findings["usage"]["status"],
                  findings["usage"]["total_tokens"])
        require(actual == (count, status, tokens), f"{arm}: unexpected findings {actual}")
        require(findings["customer_workflows_executed"] is False and
                findings["customer_savings"] is None and findings["replay_eligibility"] == "unverified",
                f"{arm}: overclaimed a scan result")
        print(f"PASS {arm}: candidates={count}, usage={status}, fixture_tokens={tokens}, report_sha256={digest}")

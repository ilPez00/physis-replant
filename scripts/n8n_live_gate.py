#!/usr/bin/env python3
"""Run scripts/n8n_claims_test.py against an isolated n8n and bridge.

The claims test needs a live n8n and a replay bridge that can be restarted
without losing its store. Doing that by hand meant a docker run, an import, a
per-workflow publish, a container restart, a bridge process and a pile of env
vars, then the same teardown in reverse — so in practice nobody re-ran it.

This does all of it in one command and always tears down:

    scripts/n8n_live_gate.py --binary target/release/replant --out /tmp/n8n-<ts>

Isolation: a fresh container name, a fresh /shared volume directory, a random
bridge port and a fresh store. It never touches the deployed replant-bridge or
~/.replant-n8n. Requires docker and the n8nio/n8n image.

Exit 0 = every claim in n8n_claims_test.py passed. Exit 1 = a claim failed
(report.json says which). Exit 2 = the harness itself could not start.
"""
import argparse
import json
import os
import pathlib
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
IMAGE = os.environ.get("REPLANT_N8N_IMAGE", "n8nio/n8n:latest")
WEBHOOK_PATHS = ("replant-claims", "replant-claims-run", "replant-claims-record")


def free_port(host):
    with socket.socket() as sock:
        sock.bind((host, 0))
        return sock.getsockname()[1]


def http_status(url, timeout=2):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except Exception:
        return None


def wait_for(label, probe, timeout, interval=0.5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if probe():
            return True
        time.sleep(interval)
    raise RuntimeError(f"timed out after {timeout}s waiting for {label}")


def docker(*args, check=True, capture=True):
    return subprocess.run(["docker", *args], check=check, capture_output=capture, text=True)


class Live:
    def __init__(self, binary: pathlib.Path, root: pathlib.Path):
        self.binary = binary.resolve()
        self.root = root.resolve()
        self.root.mkdir(mode=0o700)
        self.shared = self.root / "shared"
        self.shared.mkdir()
        self.name = f"replant-live-{secrets.token_hex(4)}"
        self.bridge = None
        self.token = secrets.token_urlsafe(32)
        self.host = "127.0.0.1"
        self.port = free_port(self.host)
        self.report = {"n8n_image": IMAGE, "container": self.name, "status": "running",
                       "binary": str(self.binary), "bridge_port": self.port,
                       "claims": None}

    # -- components ------------------------------------------------------
    def start_n8n(self):
        # --user uid:gid is the load-bearing part. The image runs as uid 1000; on a
        # dev box that happens to match the host user, so the bind mount is
        # writable and the bug hides. On CI it does not match, n8n fails to mkdir
        # /shared/n8n/.n8n with EACCES, never becomes healthy, and the failure
        # looks like "slow boot". Run the container as whoever owns the volume.
        docker("run", "-d", "--name", self.name, "--network", "host",
               "--user", f"{os.getuid()}:{os.getgid()}",
               "-e", "HOME=/shared",
               "-v", f"{self.shared}:/shared",
               "-e", "DB_TYPE=sqlite",
               "-e", "DB_SQLITE_DATABASE=/shared/db.sqlite",
               "-e", "N8N_USER_FOLDER=/shared/n8n",
               "-e", "N8N_DIAGNOSTICS_ENABLED=false",
               "-e", "N8N_SECURE_COOKIE=false",
               "-e", "N8N_LOG_LEVEL=info",
               IMAGE)
        try:
            wait_for("n8n healthz", lambda: http_status("http://127.0.0.1:5678/healthz") == 200,
                     int(os.environ.get("REPLANT_N8N_BOOT_TIMEOUT", "300")))
        except RuntimeError:
            # A boot timeout with no container state is undebuggable, and CI is
            # exactly where the timing differs from a dev box.
            self.report["container_state"] = docker(
                "inspect", "-f", "{{.State.Status}} exit={{.State.ExitCode}} "
                "err={{.State.Error}} oom={{.State.OOMKilled}}", self.name,
                check=False).stdout.strip()
            self.report["container_log"] = docker("logs", "--tail", "40", self.name,
                                                  check=False).stdout[-6000:]
            raise

    def n8n(self, *args, check=True):
        # The npm CLI on this host lacks the sqlite3 module, so drive the container's.
        # No -u: the container already runs as the host uid that owns /shared, and
        # forcing "node" would fail to write the imported DB.
        #
        # Retry once: the CLI and the n8n server share one sqlite file, so an
        # import that lands while the server is writing fails intermittently
        # ("database is locked"), which is a race, not a broken workflow.
        last = None
        for attempt in range(3):
            result = docker("exec", "-i", self.name, "n8n", *args, check=False)
            if result.returncode == 0:
                return result
            last = result
            if attempt < 2:
                time.sleep(2 + attempt * 3)
        if check:
            raise RuntimeError(
                f"n8n {args[0]} failed after 3 attempts:\n"
                f"stdout: {last.stdout.strip()[-1500:]}\n"
                f"stderr: {last.stderr.strip()[-1500:]}")
        return last

    def start_bridge(self):
        env = dict(os.environ, REPLANT_API_TOKEN=self.token)
        self.bridge = subprocess.Popen(
            [str(self.binary), "serve", "--store", str(self.root / "state"),
             "--tools", str(self.root / "tools.json"),
             "--bind", f"{self.host}:{self.port}"],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_for("replay bridge", lambda: http_status(
            f"http://{self.host}:{self.port}/healthz") == 200, 30)

    def restart_script(self):
        """The claims test restarts the bridge and expects the recipe to survive."""
        path = self.root / "restart-bridge.sh"
        path.write_text(
            "#!/bin/sh\n"
            f"kill {self.bridge.pid} 2>/dev/null\n"
            "for _ in 1 2 3 4 5 6 7 8 9 10; do\n"
            f"  kill -0 {self.bridge.pid} 2>/dev/null || break\n"
            "  sleep 0.2\n"
            "done\n"
            f"cd {self.root}\n"
            f"REPLANT_API_TOKEN={self.token} {self.binary} serve "
            f"--store {self.root / 'state'} --tools {self.root / 'tools.json'} "
            f"--bind {self.host}:{self.port} > {self.root / 'bridge-2.log'} 2>&1 &\n"
            f"echo $! > {self.root / 'bridge-2.pid'}\n")
        path.chmod(0o700)
        return path

    # -- flows -----------------------------------------------------------
    def tools(self):
        # Copy the fixture: the claims test drifts the tool *implementation* and
        # restores it, so it must never be the file in the repo.
        source = ROOT / "examples" / "fixture_tools.py"
        implementation = self.root / "tools.py"
        shutil.copy(source, implementation)
        counter = self.root / "counter"
        counter.mkdir(mode=0o700)
        # The fixture reads the counter before the first increment.
        (counter / "counter").write_text("0")
        tools = {name: {"kind": kind, "program": sys.executable,
                        "args": [str(implementation), name, str(counter)],
                        "fingerprint_files": [str(implementation)], "timeout_ms": 2000}
                 for name, kind in (("increment", "action"), ("verify", "check"))}
        (self.root / "tools.json").write_text(json.dumps(tools))

    def install_workflows(self):
        flows = self.root / "flows"
        generated = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "n8n_claims_workflows.py"),
             "--bridge", f"http://{self.host}:{self.port}", f"--token={self.token}",
             "--out", str(flows)], capture_output=True, text=True)
        if generated.returncode != 0:
            raise RuntimeError(f"workflow generation failed: {generated.stderr.strip()}")
        for path in flows.glob("*.json"):
            shutil.copy(path, self.shared / path.name)
        self.n8n("import:workflow", "--separate", "--input=/shared")
        listing = self.n8n("list:workflow").stdout
        ids = [line.split("|")[0] for line in listing.splitlines() if "|" in line]
        if len(ids) != 3:
            raise RuntimeError(f"expected 3 imported workflows, got {ids}")
        for identifier in ids:
            self.n8n("publish:workflow", f"--id={identifier}")
            self.n8n("update:workflow", f"--id={identifier}", "--active=true")
        # Registration happens on boot, after publish.
        docker("restart", self.name)
        wait_for("n8n healthz", lambda: http_status("http://127.0.0.1:5678/healthz") == 200, 180)

    def wait_for_webhooks(self):
        # n8n registers webhook paths for POST only; a GET returns 404 whether or
        # not the path exists, so a GET probe would wait forever. Posting the real
        # shape also proves the bridge wiring, and the run webhook has no effects
        # beyond a lookup.
        def registered():
            for path in WEBHOOK_PATHS:
                url = f"http://127.0.0.1:5678/webhook/{path}"
                payload = json.dumps({"request": {"prompt": "webhook probe",
                                                  "input": {"amount": 1},
                                                  "context": {"workflow": "probe"},
                                                  "recipe": {"steps": [], "checks": []},
                                                  "trace": {}}}).encode()
                request = urllib.request.Request(
                    url, data=payload, headers={"Content-Type": "application/json"})
                try:
                    with urllib.request.urlopen(request, timeout=20):
                        continue
                except urllib.error.HTTPError as error:
                    if error.code == 404:
                        return False
                except Exception:
                    return False
            return True
        wait_for("webhook registration", registered, 120)

    # -- run -------------------------------------------------------------
    def claims(self):
        restart = self.restart_script()
        env = dict(os.environ,
                   REPLANT_BIN=str(self.binary),
                   REPLANT_N8N_WEBHOOK="http://127.0.0.1:5678/webhook",
                   REPLANT_COUNTER=str(self.root / "counter" / "counter"),
                   # The claims test drifts this file and expects invalidation, so
                   # it is the implementation, not the registry JSON.
                   REPLANT_TOOLS=str(self.root / "tools.py"),
                   REPLANT_STORE=str(self.root / "state"),
                   REPLANT_RESTART_CMD=str(restart))
        finished = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "n8n_claims_test.py")],
            env=env, capture_output=True, text=True, timeout=600)
        (self.root / "claims.log").write_text(finished.stdout + finished.stderr)
        if finished.returncode != 0:
            self.report["claims_stderr"] = finished.stderr[-4000:]
            raise RuntimeError(f"claims test failed (exit {finished.returncode}); "
                               f"see {self.root / 'claims.log'}")
        payload = json.loads(finished.stdout)
        assert payload["status"] == "passed", payload
        self.report["claims"] = payload["results"]
        return payload

    def run(self):
        try:
            self.tools()
            self.start_n8n()
            self.start_bridge()
            self.install_workflows()
            self.wait_for_webhooks()
            self.claims()
            self.report["status"] = "passed"
        except Exception as error:
            self.report.update(status="failed", error=f"{type(error).__name__}: {error}")
            raise
        finally:
            self.teardown()
            (self.root / "report.json").write_text(json.dumps(self.report, indent=2))

    def teardown(self):
        docker("rm", "-f", self.name, check=False)
        for pid_file in (self.root / "bridge-2.pid",):
            if pid_file.exists():
                try:
                    os.kill(int(pid_file.read_text().strip()), 15)
                except (ProcessLookupError, ValueError):
                    pass
        if self.bridge and self.bridge.poll() is None:
            self.bridge.terminate()
            try:
                self.bridge.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.bridge.kill()
        self.report["teardown"] = "container removed, bridge stopped"


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--binary", required=True, type=pathlib.Path)
    parser.add_argument("--out", required=True, type=pathlib.Path,
                        help="new private output directory; must not already exist")
    args = parser.parse_args()
    if not args.binary.is_file():
        print(json.dumps({"status": "failed", "reason": f"no binary at {args.binary}; build with cargo build --release"}))
        return 2
    if not shutil.which("docker"):
        print(json.dumps({"status": "failed", "reason": "docker not on PATH"}))
        return 2
    os.umask(0o077)
    if args.out.exists():
        # Everything this writes is disposable; re-running a gate should not fail
        # because the last run's directory is still there.
        if any(args.out.iterdir()):
            print(json.dumps({"status": "failed",
                              "reason": f"{args.out} exists and is not empty; "
                                        "remove it or choose a new --out"}))
            return 2
    live = Live(args.binary, args.out)
    try:
        live.run()
    except Exception:
        print(json.dumps({"status": live.report.get("status", "failed"),
                          "error": live.report.get("error"),
                          "report": str(live.root / "report.json")}))
        return 1
    print(json.dumps({"status": "PASS", "claims": len(live.report["claims"]),
                      "report": str(live.root / "report.json")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

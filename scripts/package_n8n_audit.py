"""Build the standalone local Replant skill from the pinned Replant binary."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


root = Path(__file__).resolve().parents[1]
template = root / "packaging/replant-n8n-audit"
parser = argparse.ArgumentParser(description=__doc__)
source = parser.add_mutually_exclusive_group(required=True)
source.add_argument("--previous-zip", type=Path)
source.add_argument("--binary", type=Path, help="Use the pinned executable from a verified skill release")
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()


def digest(body):
    return hashlib.sha256(body).hexdigest()


if args.binary:
    with args.binary.open("rb") as stream:
        binary = stream.read(1837593)
else:
    with ZipFile(args.previous_zip) as previous:
        entry = previous.getinfo("agensi-replant/bin/replant")
        if entry.file_size != 1837592:
            raise SystemExit("unexpected executable size in previous package")
        binary = previous.read(entry)
if digest(binary) != "ca51c5c9e4c761385b5fc6b716718e1e1c5e04cb5ccc0a615ee21551fe82bcb2":
    raise SystemExit("previous package executable does not match the retained pin")
scanner = (root / "scripts/scan_automation.py").read_bytes()
if digest(scanner) != "4fdbf544f77180bf57bf68ac0cce84d71c9de9405d6963d4372c172d11aadb05":
    raise SystemExit("scanner no longer matches archive provenance; verify new source and rebuild")

files = {name: (template / name).read_bytes() for name in (
    "SKILL.md", "README.md", "assets/workflow.json", "assets/executions.json", "scripts/verify_example.py",
)}
files.update({"bin/replant": binary, "scripts/scan_automation.py": scanner,
              "LICENSE": (root / "LICENSE").read_bytes(), "NOTICE": (root / "NOTICE").read_bytes()})
files["MANIFEST.sha256"] = "".join(f"{digest(body)}  {name}\n" for name, body in sorted(files.items())).encode()
if sum(map(len, files.values())) >= 50_000_000:
    raise SystemExit("package exceeds 50 MB before compression")
with ZipFile(args.output, "x") as archive:
    for name, body in sorted(files.items()):
        entry = ZipInfo(name)
        entry.create_system = 3
        entry.external_attr = (0o100755 if name == "bin/replant" else 0o100644) << 16
        archive.writestr(entry, body, compress_type=ZIP_DEFLATED)
print(f"Wrote {args.output} ({args.output.stat().st_size} bytes, {len(files)} files)")

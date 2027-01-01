"""Deterministic, allow-listed Agensi build; no dependencies bundled."""
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile, ZipInfo
import io

root = Path(__file__).resolve().parents[1]
src = root / 'packaging/physis-replant'
out = root / 'release/agensi'
out.mkdir(parents=True, exist_ok=True)
paths = ['SKILL.md', 'LICENSE', 'README.md', 'scripts/replant.py'] + [
    'references/' + name + '.md' for name in ['examples', 'recipe-spec', 'security-model', 'verification']]
buf = io.BytesIO()
with ZipFile(buf, 'w') as archive:
    for name in paths:
        path = (root if name == 'LICENSE' else src) / name
        assert path.resolve() == path
        data = path.read_bytes()
        assert '\0' not in data.decode() and (not name.endswith('.py') or len(data) < 20000)
        entry = ZipInfo(name)
        entry.create_system = 3
        entry.external_attr = 0o100644 << 16
        archive.writestr(entry, data)
body = buf.getvalue()
assert len(body) < 500000
dest = out / 'physis-replant-agensi.zip'
dest.write_bytes(body)
line = f'{sha256(body).hexdigest()}  {dest.name}\n'
(out / 'SHA256SUMS').write_text(line)
print(len(body), line)

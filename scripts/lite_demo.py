"""Developer-only: compare two checked reductions and capture actual runner stdout."""
import csv
import io
import json
from pathlib import Path
import platform
import runpy
import subprocess
import sys
import tempfile
from time import perf_counter
from zipfile import ZipFile

base = Path(__file__).resolve().parent
archive = base / 'physis-replant-agensi.zip'
if not archive.exists():
    archive = base.parent / 'release/agensi' / archive.name
out = archive.parent
events = []


def fixed(rows):
    result = {}
    for k,v in rows:
        result[k] = result.get(k, 0) + int(v)
    groups = {}
    for k,v in reversed(rows):
        groups.setdefault(k, []).append(int(v))
    assert {k:sum(vs) for k,vs in groups.items()} == result
    assert sum(result.values()) == sum(int(v) for _,v in rows)
    return result


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    job = tmp/'job.py'
    job.write_bytes(ZipFile(archive).read('scripts/replant.py'))
    work = tmp/'sandbox'
    work.mkdir()
    src = work/'sales.csv'
    src.write_text('region,cents\nEast,12\nEast,3\n')
    start = perf_counter()

    def call(*args, expected=0):
        p = subprocess.run([sys.executable,'-I','-B',job,*args], cwd=work, capture_output=True, timeout=15)
        assert p.returncode == expected, p.stderr
        events.append([perf_counter()-start, 'o', '$ python3 -I -B job.py '+' '.join(args)+'\r\n'+p.stdout.decode().strip()+'\r\n'])
        return json.loads(p.stdout)

    recipe = call('create','sum','region','cents')
    (work/'monthly.json').write_text(json.dumps(recipe))
    call('validate','monthly.json')
    args = ('monthly.json','sales.csv','report.json')
    plan = call('dry-run',*args)
    # Permission applies only to this synthetic test fixture.
    receipt = call('execute',*args,'--approve',plan['pin'])
    assert receipt == call('verify',*args)
    assert receipt['sha256'] == plan['expected_sha256']
    result = json.loads((work/'report.json').read_text())['result']
    assert result == {'East':15}
    elapsed = perf_counter()-start
    src.write_text('region,usd\nEast,12\n')
    refusal = call('dry-run',*args[:-1],'next.json',expected=2)
    assert not (work/'next.json').exists()
    frames = [dict(version=2,width=100,height=30)] + events
    (out/'demo.cast').write_text(''.join(json.dumps(f)+'\n' for f in frames))
    runner = runpy.run_path(str(job))
    rows = list(csv.reader(io.StringIO(''.join(f'R{i%10},{i}\n' for i in range(1000)))))
    def replay(rows):
        params = ('sum',rows,[],[])
        value = runner['transform'](*params)
        runner['check'](*params,value)
        return value
    table = []
    for n in (1,10,100):
        times = {}
        for fn in (fixed,replay):
            t = perf_counter()
            for _ in range(n):
                value = fn(rows)
                assert value == {f'R{i}':49500+100*i for i in range(10)}
            times[fn.__name__] = round((perf_counter()-t)*1000,3)
        table.append([n,times['fixed'],times['replay']])
    stats = dict(python=platform.python_version(), system=platform.system(), first_seconds=round(elapsed,3),
                 total_ms=table, check=receipt['verification'], refusal=refusal['reason'])
    (out/'timings.json').write_text(json.dumps(stats,indent=2)+'\n')
    print(stats)

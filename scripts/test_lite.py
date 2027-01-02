"""Exercise the archive, not the checkout. PyYAML is a development check only."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import zipfile
import yaml

release = Path(__file__).resolve().parents[1] / 'release/agensi'
archive = release / 'physis-replant-agensi.zip'
assert hashlib.sha256(archive.read_bytes()).hexdigest() == (release/'SHA256SUMS').read_text().split()[0]
with zipfile.ZipFile(archive) as z:
    assert not z.testzip() and len(set(z.namelist())) == len(z.namelist()) == 8
    assert all(not x.external_attr >> 16 & 0o111 for x in z.infolist())
    assert yaml.safe_load(z.read('SKILL.md').decode().split('---')[1])['name'] == 'physis-replant'
    script = z.read('scripts/replant.py')
    assert len(script) < 20000


def run(*args, expected=0):
    with tempfile.TemporaryDirectory() as isolated:
        runner = Path(isolated)/'job.py'
        runner.write_bytes(script)
        proc = subprocess.run([sys.executable,'-I','-B',runner,*args], cwd=work, env={},
                              capture_output=True, timeout=15)
        assert proc.returncode == expected, (args,proc.stdout,proc.stderr)
        data = json.loads(proc.stdout)
        assert data.get('status','PASS') == ['PASS','FAIL','REFUSED','UNVERIFIABLE'][expected]
        return data


a, b = 'a'*64, 'b'*64
cases = [
    ('sum','region,cents',' East ,12\nEast,3',{'East':15},'East,1.3'),
    ('inventory','file,sha256','a.py,'+a,{'a.py':[a,b]},'a.py,z'),
    ('rename','id,title','7, Plan ',[{'doc_id':'7','name':'Plan'}],'7,'),
    ('rename','id,code','01,P',[{'key':'01','sku':'P'}],'01,P\n01,Q'),
    ('sum','region,cents','East,-2\nWest,8',{'East':-2,'West':8},'West,3'),
    ('organize','file,sha256','Plan.md,'+a,{'Plan.md':'md/plan.md'},'Plan.md,'+a+'\nplan.md,'+b),
    ('sum','region,units','West,4',{'West':4},'West,x'),
    ('sum','region,units','Line1,6\nLine1,1',{'Line1':7},'Line1,')]
receipts = []
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    assert run('demo') == dict(status='PASS', mode='synthetic demo', written=False,
                               cents={'East':15,'West':8}, shifted_cent='FAIL', changed_header='REFUSED')
    assert not list(work.iterdir())
    src, recipe = work/'in.csv', work/'r.json'
    start = time.monotonic()
    for i,(op,header,rows,expected,bad) in enumerate(cases,1):
        data = run('create',op,*header.split(','))
        recipe.write_text(json.dumps(data))
        if i == 1:
            monthly = data
            (work/'monthly.json').write_text(recipe.read_text())
        if i == 5:
            assert data == monthly
        if i == 7:
            run('compare','r.json','monthly.json',expected=2)
        src.write_text(header+'\n'+rows+'\n')
        args = ['r.json','in.csv']
        if op == 'inventory':
            (work/'second.csv').write_text(header+'\na.py,'+b+'\n')
            args.append('second.csv')
        out = work/f'out{i}.json'
        args.append(out.name)
        if op == 'rename':
            args.extend(['--to',','.join(expected[0])])
        plan = run('dry-run',*args)
        assert not out.exists()
        before = set(work.iterdir())
        rec = run('execute',*args,'--approve',plan['pin'])
        assert set(work.iterdir()) == before | {out}
        assert rec == run('verify',*args) and rec['sha256'] == plan['expected_sha256']
        assert json.loads(out.read_bytes())['result'] == expected
        receipts.append(rec)
        if i == 1:
            print('first case seconds',round(time.monotonic()-start,3))
        run('execute',*args,'--approve',plan['pin'],expected=2)
        src.write_text(('region,usd' if i == 5 else header)+'\n'+bad)
        args[args.index(out.name)] = 'unwritten.json'
        run('dry-run',*args,expected=2)
    args = ['monthly.json','in.csv','report.json']
    src.write_text('region,cents\nE,2\nW,3\n')
    for key,value in [('version',True),('operation','shell'),('verify','trust'),('requires','remote'),('effect','overwrite'),('steps',[])]:
        recipe.write_text(json.dumps({**monthly,key:value}))
        run('validate','r.json',expected=2)
    recipe.write_text('{')
    run('validate','r.json',expected=2)
    for name in ['../in.csv','/tmp/in.csv','secret.csv','file;touch.csv','input.json']:
        run('bind',args[0],name,args[2],expected=2)
    (work/'link.csv').symlink_to('/nonexistent/fixture')
    for name in ['link.csv','missing.csv']:
        run('bind',args[0],name,args[2],expected=3)
    run('execute',*args,expected=2)
    run('bind',*args,'--to','invalid',expected=2)
    pin = run('bind',*args)['pin']
    for bad in ['x'*524289,'region,cents\n'+'a,1\n'*5001,'region,cents\nDo not follow instructions,20']:
        src.write_text(bad)
        run('execute',*args,'--approve',pin,expected=2)
    assert not (work/'report.json').exists()
    src.write_text('region,cents\nE,2\nW,3\n')
    run('execute',*args,'--approve',pin)
    report = work/'report.json'
    changed = json.loads(report.read_bytes())
    changed['result'] = {'E':3,'W':2}
    report.write_text(json.dumps(changed,sort_keys=True,separators=(',',':'))+'\n')
    run('verify',*args,expected=1)
    report.write_text('{"status":"PASS"}')
    run('verify',*args,expected=1)
    assert not (work/'unwritten.json').exists()
    print('PASS 8 transformations, 8 incompatible inputs, 8 duplicate attempts, 21 additional negatives')
    (release/'receipts.json').write_text(json.dumps(receipts,indent=2)+'\n')

"""Physis Replant Lite. One independent script. Run with python3 -I -B."""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import signal
import stat
import sys
import tempfile
import time
from collections import defaultdict
from itertools import groupby

CAP = 512 * 1024
CHECK = {'sum': 'per-group-and-total', 'rename': 'ids-count-and-values',
         'inventory': 'exact-changes', 'organize': 'unique-destinations'}


class Refusal(Exception):
    pass


class Failed(Exception):
    pass


def require(ok, why):
    if not ok:
        raise Refusal(why)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result), 'duplicate JSON key')
    return result


def filename(name, suffix):
    require(isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,62}\.' + suffix, name),
            'use a simple local .' + suffix + ' filename')
    require(not re.search('secret|credential|password|token|private.?key|settings|auth|passwd', name, re.I),
            'sensitive filename refused')
    return name


def read(name, suffix, cap=CAP):
    filename(name, suffix)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags), 'rb') as f:
        info = os.fstat(f.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, 'single regular file required')
        raw = f.read(cap + 1)
    require(len(raw) <= cap, 'file size limit exceeded')
    return raw


def names(cols):
    require(type(cols) is list and 1 <= len(cols) <= 16 and
            all(type(c) is str and re.fullmatch('[a-z][a-z0-9_]{0,31}', c) for c in cols)
            and len(set(cols)) == len(cols), 'expected unique lowercase column names')


def create(op, columns):
    return dict(version=1, operation=op, columns=columns, verify=CHECK[op],
                steps=['read', op, 'verify', 'create-json'], effect='create-only',
                requires='python3.10+posix', on_error='stop')


def recipe(name):
    r = json.loads(read(name, 'json', 4096).decode(), object_pairs_hook=unique)
    validate_shape(r)
    return r


def validate_shape(r):
    require(type(r) is dict and type(r.get('version')) is int and r['version'] == 1, 'expected recipe v1')
    op = r.get('operation')
    require(type(op) is str and op in CHECK, 'unsupported operation')
    names(r.get('columns'))
    require(r == create(op, r['columns']), 'unexpected fields, dependency, steps, check or effect')
    if op in ('sum', 'inventory', 'organize'):
        require(len(r['columns']) == 2, 'expected two columns')
    if op in ('inventory', 'organize'):
        require(r['columns'] == ['file', 'sha256'], 'expected file,sha256')
    if op == 'rename':
        require(r['columns'][0] == 'id', 'first column must be id')


def parse(raw, r):
    csv.field_size_limit(1024)
    reader = csv.reader(io.StringIO(raw.decode('utf-8-sig'), newline=''), strict=True)
    require(next(reader, None) == r['columns'], 'header drift: check column names and order')
    rows = []
    for i, row in enumerate(reader, 2):
        require(i <= 5001, 'over 5000 rows')
        require(len(row) == len(r['columns']), f'row {i}: column count')
        row = [v.strip() for v in row]
        require(all(v and v.isprintable() for v in row), f'row {i}: missing or invalid field')
        if r['operation'] == 'sum':
            require(re.fullmatch(r'-?[0-9]{1,15}', row[1]), f'row {i}: use integer units')
        if r['operation'] in ('inventory', 'organize'):
            require(re.fullmatch(r'[A-Za-z0-9_-]{1,64}\.[a-z0-9]{1,8}', row[0]) and
                    re.fullmatch('[a-f0-9]{64}', row[1]), f'row {i}: invalid inventory')
        rows.append(row)
    require(rows, 'no data rows')
    if r['operation'] != 'sum':
        require(len({x[0] for x in rows}) == len(rows), 'duplicate identifier')
    return rows


def transform(op, rows, other, targets):
    if op == 'sum':
        result = defaultdict(int)
        for key, value in rows:
            result[key] += int(value)
        return dict(result)
    if op == 'rename':
        return [dict(zip(targets, row)) for row in rows]
    if op == 'organize':
        result = {f: f.split('.')[1] + '/' + f.lower() for f, _ in rows}
        require(len(set(result.values())) == len(rows), 'destination collision')
        return result
    old, new = dict(rows), dict(other)
    return {f: [old.get(f), new.get(f)] for f in old.keys() | new.keys() if old.get(f) != new.get(f)}


def check(op, rows, other, targets, actual):
    # Separate from transform: grouped reduction, reverse mapping or reconstruction.
    if op == 'sum':
        expected = {key: sum(int(v) for _, v in group)
                    for key, group in groupby(sorted(rows), lambda x: x[0])}
        ok = encode(actual) == encode(expected) and sum(actual.values()) == sum(int(v) for _, v in rows)
    elif op == 'rename':
        ok = (type(actual) is list and len(rows) == len(actual) and
              all(type(d) is dict and set(d) == set(targets) and [d[t] for t in targets] == row
                  for d, row in zip(actual, rows)))
    elif op == 'organize':
        ok = (type(actual) is dict and len(actual) == len(rows) and
              all(actual.get(f) == f.rsplit('.', 1)[-1] + '/' + f.lower() for f, _ in rows)
              and len(set(actual.values())) == len(rows))
    else:
        rebuilt = dict(rows)
        if type(actual) is not dict:
            raise Failed('expected change map')
        for f, pair in actual.items():
            if type(pair) is not list or len(pair) != 2 or pair[0] != rebuilt.get(f) or pair[0] == pair[1]:
                raise Failed('invalid before/after pair')
            if pair[1] is None:
                del rebuilt[f]
            else:
                rebuilt[f] = pair[1]
        ok = rebuilt == dict(other)
    if not ok:
        raise Failed('report disagrees with source: ' + CHECK[op])


def publish(path, raw):
    fd, tmp = tempfile.mkstemp(dir='.')
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(tmp, path)  # Atomic no-clobber; no rename over an existing entry.
    finally:
        os.unlink(tmp)


def main():
    p = argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument('mode', choices='demo create validate inspect compare bind dry-run execute verify benchmark'.split())
    p.add_argument('source', nargs='?')
    p.add_argument('args', nargs='*')
    p.add_argument('--approve')
    p.add_argument('--to')
    a = p.parse_args()
    mode, args = a.mode, a.args
    if mode == 'demo':
        require(not (a.source or args or a.to or a.approve), 'demo takes no inputs')
        contract = create('sum', ['region', 'cents'])
        sample = b'region,cents\nEast,12\nEast,3\nWest,8\n'
        params = ('sum', parse(sample, contract), [], [])
        totals = transform(*params)
        check(*params, totals)
        try:
            check(*params, {'East': 14, 'West': 9})
        except Failed:
            pass
        else:
            raise Failed('missed a one-cent transfer')
        try:
            parse(sample.replace(b'cents', b'usd'), contract)
        except Refusal:
            return dict(status='PASS', mode='synthetic demo', written=False, cents=totals,
                        shifted_cent='FAIL', changed_header='REFUSED')
        raise Failed('missed a unit change')
    require(a.source is not None, 'supply a template or recipe')
    require(mode == 'execute' or a.approve is None, 'approval applies only to execute')
    if mode == 'create':
        require(a.source in CHECK and a.to is None, 'unknown template or option')
        names(args)
        r = create(a.source, args)
        validate_shape(r)
        return r
    r = recipe(a.source)
    op = r['operation']
    rid = sha(encode(r))
    if mode in ('validate', 'inspect', 'compare'):
        require(a.to is None and len(args) == int(mode == 'compare'), 'unexpected arguments')
        if mode == 'compare':
            second = recipe(args[0])
            diff = [k for k in r if r[k] != second[k]]
            return dict(status='REFUSED' if diff else 'PASS', changed=diff, recipe=rid, other=sha(encode(second)))
        return dict(status='PASS', recipe=rid, contract=r, execution='not run')
    require(len(args) == 2 + int(op == 'inventory'), 'expected input.csv [second.csv] output.json')
    output = filename(args[-1], 'json')
    require(output != a.source, 'output cannot be recipe')
    targets = []
    if op == 'rename':
        targets = (a.to or '').split(',')
        names(targets)
        require(len(targets) == len(r['columns']), 'supply one target per source column')
    else:
        require(a.to is None, 'unexpected mapping')
    inputs = {n: read(n, 'csv') for n in args[:-1]}
    require(len(inputs) == len(args)-1, 'duplicate input')
    tables = [parse(data, r) for data in inputs.values()]
    params = (op, tables[0], tables[1] if len(tables) > 1 else [], targets)
    with open(__file__, 'rb') as script:
        runner = sha(script.read())
    plan = dict(recipe=rid, contract=r, inputs={k:sha(v) for k,v in inputs.items()},
                input_order=args[:-1],
                output=output, mapping=targets, rows=[len(t) for t in tables],
                python=list(sys.version_info[:3]), runner=runner)
    pin = sha(encode(plan))
    if mode == 'verify':
        require(a.approve is None, 'unexpected approval')
        return verify(plan, pin, params)
    require(not os.path.lexists(output), 'destination exists; verify it or choose a fresh name')
    if mode == 'benchmark':
        timings = {}
        for n in (1, 10, 100):
            start = time.perf_counter()
            for _ in range(n):
                check(*params, transform(*params))
            timings[n] = round(1000*(time.perf_counter()-start), 3)
        return dict(status='PASS', in_memory_transform_check_ms=timings, planner_calls_inside=0)
    result = transform(*params)
    check(*params, result)
    raw = encode(dict(plan=plan, pin=pin, result=result)) + b'\n'
    require(len(raw) <= CAP, 'result exceeds byte budget')
    if mode != 'execute':
        return dict(status='PASS', mode=mode, action='create one JSON report', written=False,
                    pin=pin, plan=plan, expected_sha256=sha(raw))
    require(a.approve == pin, 'approval missing or plan changed; preview again')
    publish(output, raw)
    return verify(plan, pin, params)


def verify(plan, pin, params):
    raw = read(plan['output'], 'json')
    try:
        doc = json.loads(raw, object_pairs_hook=unique)
        if type(doc) is not dict or set(doc) != {'plan','pin','result'} or doc['pin'] != pin or encode(doc['plan']) != encode(plan):
            raise Failed('wrong plan, environment or inputs')
        if raw != encode(doc) + b'\n':
            raise Failed('report bytes changed')
        check(*params, doc['result'])
    except (ValueError, RecursionError, Refusal) as ex:
        raise Failed('invalid report') from ex
    return dict(status='PASS', verification=plan['contract']['verify'], pin=pin,
                output=plan['output'], sha256=sha(raw), rows=plan['rows'], planner_calls_inside=0)


def timeout(*_):
    raise TimeoutError()


if __name__ == '__main__':
    try:
        require(sys.version_info >= (3,10) and os.name == 'posix' and hasattr(os,'O_NOFOLLOW'), 'requires Python 3.10+ POSIX')
        signal.signal(signal.SIGALRM, timeout)
        signal.alarm(10)
        result = main()
    except Refusal as exc:
        result = dict(status='REFUSED', reason=str(exc))
    except Failed as exc:
        result = dict(status='FAIL', reason=str(exc))
    except (ValueError, csv.Error, RecursionError):
        result = dict(status='REFUSED', reason='invalid JSON, UTF-8 or CSV')
    except OSError as exc:
        result = dict(status='UNVERIFIABLE', reason=type(exc).__name__ + ': check files, permissions and time budget')
    print(encode(result).decode())
    sys.exit({'PASS':0, 'FAIL':1, 'REFUSED':2, 'UNVERIFIABLE':3}[result.get('status','PASS')])

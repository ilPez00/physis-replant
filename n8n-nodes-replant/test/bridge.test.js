'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');
const { randomUUID } = require('node:crypto');
const { mkdtemp, writeFile, readFile, mkdir, rm } = require('node:fs/promises');
const { createServer } = require('node:net');
const { tmpdir } = require('node:os');
const { join, resolve } = require('node:path');
const { setTimeout: delay } = require('node:timers/promises');
const { Replant } = require('../nodes/Replant/Replant.node.js');

test('node records and replays against a real local bridge and independent fixture', { timeout: 15000 }, async (t) => {
  assert.ok(process.env.REPLANT_BIN, 'Set REPLANT_BIN to a built or verified release binary');
  const root = await mkdtemp(join(tmpdir(), 'replant-node-'));
  const counter = join(root, 'counter');
  const fixture = resolve(__dirname, '../../examples/fixture_tools.py');
  const python = execFileSync('python3', ['-c', 'import sys; print(sys.executable)'], { encoding: 'utf8' }).trim();
  let child;
  let closed;
  t.after(async () => {
    if (child) {
      child.kill();
      await closed;
    }
    await rm(root, { recursive: true, force: true });
  });
  await mkdir(counter, { mode: 0o700 });
  await writeFile(join(counter, 'counter'), '0');
  const tools = Object.fromEntries([['increment', 'action'], ['verify', 'check']].map(([name, kind]) => [name, {
    kind, program: python, args: [fixture, name, counter], fingerprint_files: [fixture], timeout_ms: 2000,
  }]));
  const registry = join(root, 'tools.json');
  await writeFile(registry, JSON.stringify(tools), { mode: 0o600 });
  const token = randomUUID();
  const listener = createServer();
  await new Promise((ok, fail) => listener.on('error', fail).listen(0, '127.0.0.1', ok));
  const host = `127.0.0.1:${listener.address().port}`;
  await new Promise((ok, fail) => listener.close(err => err ? fail(err) : ok()));
  const baseUrl = `http://${host}`;
  child = spawn(resolve(process.env.REPLANT_BIN), ['serve', '--store', join(root, 'state'), '--tools', registry, '--bind', host], {
    env: { ...process.env, REPLANT_API_TOKEN: token }, stdio: 'ignore',
  });
  let startError;
  closed = new Promise((ok) => {
    child.once('error', (err) => { startError = err; });
    child.once('close', ok);
  });
  let healthy = false;
  for (let i = 0; i < 50 && !healthy; i++) {
    if (startError) throw startError;
    healthy = await fetch(`${baseUrl}/healthz`, { signal: AbortSignal.timeout(200) }).then(res => res.ok, () => false);
    if (!healthy) await delay(50);
  }
  assert.ok(healthy, 'loopback bridge did not start');
  const node = new Replant();
  async function invoke(operation, payload) {
    const [[item]] = await node.execute.call({
      getCredentials: async () => ({ baseUrl, token }),
      getInputData: () => [{ json: {} }],
      getNodeParameter: (key, _, fallback) => ({ operation, payload })[key] ?? fallback,
      helpers: {
        async httpRequest({ url, method, headers, body, timeout }) {
          const response = await fetch(url, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(timeout) });
          assert.ok(response.ok, `unexpected bridge HTTP ${response.status}`);
          return response.json();
        },
      },
    });
    return item.json;
  }
  const request = { prompt: 'increment once', input: { amount: 1 }, context: { workflow: 'community-node-smoke' } };
  assert.equal((await invoke('run', request)).status, 'miss');
  assert.equal(await readFile(join(counter, 'counter'), 'utf8'), '0');
  const recipe = { steps: [{ tool: 'increment', input: request.input }], checks: [{ tool: 'verify', input: {} }] };
  assert.equal((await invoke('record', { request, recipe, trace: { provider: 'none:test' } })).status, 'succeeded');
  assert.equal((await invoke('run', request)).status, 'succeeded');
  assert.equal(await readFile(join(counter, 'counter'), 'utf8'), '2');
  const checks = (await readFile(join(counter, 'checks.jsonl'), 'utf8')).trim().split('\n').map(JSON.parse);
  assert.deepEqual(checks, [{ ok: true, count: 1 }, { ok: true, count: 2 }]);
});

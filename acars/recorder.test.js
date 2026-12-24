// A parked aircraft in the MSFS menu must not raise the "no released flight" warning.
'use strict';
const { test } = require('node:test');
const assert = require('node:assert');
const { spawn } = require('node:child_process');
const fs = require('fs'), http = require('http'), os = require('os'), path = require('path');

const s = (t, more) => JSON.stringify({ k: 's', t, seg: 1, lat: 60.2, lon: 11.1, alt: 676, agl: 0, gs: 0, ias: 0, vs: 0, fuel: 3000, gw: 60000, rate: 1, slew: 0, og: 1, pb: 0, eng: 0, ...more });

async function run(lines) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'nwc-'));
  fs.writeFileSync(path.join(dir, 'in.jsonl'), lines.join('\n'));
  const srv = http.createServer((q, r) => { r.setHeader('Content-Type', 'application/json'); r.end('{"flight":null}'); });
  await new Promise(ok => srv.listen(0, '127.0.0.1', ok));
  const port = srv.address().port;
  const p = spawn(process.execPath, [path.join(__dirname, 'recorder.js'), '--board', `http://127.0.0.1:${port}`, '--dir', path.join(dir, 'fl'),
    '--replay', path.join(dir, 'in.jsonl'), '--speed', '20', '--now', '--pipe', `nwc-test-${port}`]);
  let out = '';
  p.stdout.on('data', d => { out += d; });
  await new Promise(ok => setTimeout(ok, 2500));
  p.kill(); srv.close();
  fs.rmSync(dir, { recursive: true, force: true });
  return out;
}

test('a parked aircraft in the menu gives no warning; one that moves does', async () => {
  const still = Array.from({ length: 40 }, (_, i) => s(i));
  const [menu, moves] = await Promise.all([run(still), run([...still, ...Array.from({ length: 20 }, (_, i) => s(40 + i, { gs: 5, eng: 2 }))])]);
  assert.match(menu, /Ready\. Waiting/);
  assert.doesNotMatch(menu, /NO RELEASED FLIGHT/);
  assert.match(moves, /NO RELEASED FLIGHT/);
});

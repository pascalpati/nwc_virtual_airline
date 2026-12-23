// Starts everything for a flying evening in one window: the way to the cloud
// board, the board's page in the browser, and the ACARS recorder. Whatever
// stops by itself is started again. Closing the window stops it all.
//
//   node start.js [--port 8767] [--no-open]
'use strict';
const fs = require('fs'), path = require('path');
const { spawn } = require('child_process');
const { parseArgs } = require('util');
const { Link } = require('./link');
const { proxy } = require('./proxy');

const { values: args } = parseArgs({ options: { port: { type: 'string', default: '8767' }, 'no-open': { type: 'boolean', default: false } } });
const PORT = Number(args.port), HERE = `http://127.0.0.1:${PORT}/`, ALREADY = 3;
const say = t => console.log(`${new Date().toISOString().slice(0, 19).replace('T', ' ')}  ${t}`);
const open = url => { if (!args['no-open']) spawn('cmd', ['/c', 'start', '', url], { stdio: 'ignore', windowsHide: true }); };

const file = path.join(__dirname, 'config.json');
if (!fs.existsSync(file)) { say('No acars/config.json: copy config.example.json and put the board address in it.'); process.exit(1); }
const link = new Link(JSON.parse(fs.readFileSync(file, 'utf8')).board);

let stopping = false, child = null, told = '';
const once = t => { if (t !== told) { told = t; say(t); } };

function recorder() {
  if (stopping) return;
  const began = Date.now();
  child = spawn(process.execPath, [path.join(__dirname, 'recorder.js')], { stdio: 'inherit', env: { ...process.env, NWC_START: '1' } });
  child.on('exit', code => {
    child = null;
    if (stopping) return process.exit(0);
    if (code === ALREADY) once('ACARS already runs in another window. If you close that one, this window takes over.');
    else say(`*** ACARS stopped (${code}): starting it again. A flight in progress goes on. ***`);
    setTimeout(recorder, code === ALREADY ? 30000 : Date.now() - began > 60000 ? 1000 : 10000);
  });
}

async function check() {                  // say once whether the board answers
  try {
    await link.call('GET', '/api/acars/flight?sim=0&title=');
    say(`The board is open at ${link.local ? link.base : HERE}`);
  } catch (e) {
    once(`*** The board can't be reached yet: ${e.message}. Trying again. ***`);
    setTimeout(check, 10000);
  }
}

function run() { open(link.local ? link.base : HERE); check(); recorder(); }

if (link.local) run();
else {
  const server = proxy(link);
  let started = false;
  server.on('listening', () => { if (!started) { started = true; run(); } else say('This window now keeps the board open.'); });
  server.on('error', async e => {
    if (e.code !== 'EADDRINUSE') { say(`*** ${e.message} ***`); process.exit(1); }
    const ours = await fetch(HERE + 'nwc-start', { signal: AbortSignal.timeout(5000) }).then(r => r.text()).then(t => t === 'nwc').catch(() => false);
    if (ours && !started) { say('NWC is already running in another window: opening the board.'); open(HERE); return setTimeout(() => process.exit(0), 3000); }
    if (!started) { started = true; say(`Another program already uses port ${PORT} (an earlier connection to the board?). It is used while it runs.`); run(); }
    setTimeout(() => server.listen(PORT, '127.0.0.1'), 10000);
  });
  server.listen(PORT, '127.0.0.1');
}

const bye = () => { stopping = true; if (!child) process.exit(0); setTimeout(() => process.exit(0), 4000); };
process.on('SIGINT', bye); process.on('SIGTERM', bye); process.on('SIGHUP', bye);

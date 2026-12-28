// NWC ACARS recorder (docs/acars_design.md). Waits for a released flight and
// for MSFS, saves the flight to disk, and reports it to the dispatch board.
// It knows nothing about money or rules: the board works out the flight.
//
//   node recorder.js                       the board in config.json
//   node recorder.js --board http://127.0.0.1:8766
//   node recorder.js --replay file.jsonl [--speed 100] [--now]     tests, without MSFS
'use strict';
const fs = require('fs'), net = require('net'), path = require('path'), zlib = require('zlib');
const { parseArgs } = require('util');
const { Link } = require('./link');

const { values: args } = parseArgs({ options: { board: { type: 'string' }, dir: { type: 'string' }, replay: { type: 'string' },
  speed: { type: 'string', default: '100' }, now: { type: 'boolean', default: false }, pipe: { type: 'string', default: 'nwc-acars' } } });
const DIR = path.resolve(args.dir || path.join(__dirname, '..', 'data', 'flights'));
const LIVE_MS = args.replay ? 200 : 15000, IDLE_MS = args.replay ? 300 : 60000, READY_MS = args.replay ? 300 : 15000;
const BATCH = 400;
const SPARE = 'UNASSIGNED-', SPARES = 10;    // flights recorded without a release; the newest ones are kept

fs.mkdirSync(DIR, { recursive: true });
function log(text) {
  const line = `${new Date().toISOString().slice(0, 19).replace('T', ' ')}  ${text}`;
  console.log(line);
  try { fs.appendFileSync(path.join(DIR, 'acars.log'), line + '\n'); } catch { /* the console still has it */ }
}

function boardAddress() {
  if (args.board) return args.board;
  const f = path.join(__dirname, 'config.json');
  if (!fs.existsSync(f)) { log('No acars/config.json: copy config.example.json and put the board address in it.'); process.exit(1); }
  return JSON.parse(fs.readFileSync(f, 'utf8')).board;
}

// One flight on disk: rec.jsonl (everything), live.jsonl (what the board gets
// during the flight), state.json (how much of it has been sent).
class Flight {
  constructor(info) {
    this.id = info.id; this.name = `${info.o}-${info.d}`;
    if (!/^[0-9A-Z-]+$/.test(this.id)) throw new Error('bad flight number');
    this.dir = path.join(DIR, this.id);
    fs.mkdirSync(this.dir, { recursive: true });
    const lines = f => (fs.existsSync(this.file(f)) ? fs.readFileSync(this.file(f), 'utf8').split('\n').filter(Boolean) : []);
    this.live = lines('live.jsonl').map(l => { try { return JSON.parse(l); } catch { return null; } });
    let st = {};
    try { st = JSON.parse(fs.readFileSync(this.file('state.json'), 'utf8')); } catch { /* a new flight */ }
    this.sent = Math.min(st.sent || 0, this.live.length);
    const past = lines('rec.jsonl').reverse().map(l => { try { return JSON.parse(l); } catch { return null; } }).find(x => x && x.k === 's');
    this.t0 = past ? past.t : 0;            // continue the clock after a restart
    this.seg0 = past ? past.seg : 0;
    this.base = null; this.buf = []; this.lastRec = -99; this.lastLive = -Infinity; this.cpu = process.cpuUsage(); this.since = Date.now();
  }
  file(n) { return path.join(this.dir, n); }
  shift(x) {                                // this recorder's clock -> the flight's clock
    if (this.base === null) this.base = { t: x.t, seg: x.seg - 1 };
    return { ...x, t: Math.round((x.t - this.base.t + this.t0) * 1000) / 1000, ...(x.seg === undefined ? {} : { seg: x.seg - this.base.seg + this.seg0 }) };
  }
  sample(x, urgent) {
    x = this.shift(x);
    const still = x.og && x.pb && x.gs < 0.5, wall = Date.now();
    if (urgent || x.t - this.lastRec >= (still ? 10 : x.agl > 10000 ? 5 : 0) || x.seg !== this.lastSeg) {
      this.buf.push(x); this.lastRec = x.t;
    }
    if (urgent || wall - this.lastLive >= LIVE_MS || x.seg !== this.lastSeg) {
      this.live.push(x); this.lastLive = wall;
      fs.appendFileSync(this.file('live.jsonl'), JSON.stringify(x) + '\n');
      this.lastSeg = x.seg;
      return true;
    }
    return false;
  }
  frame(f) { if (this.base) this.buf.push(this.shift(f)); }
  flush() {
    if (!this.buf.length) return;
    fs.appendFileSync(this.file('rec.jsonl'), this.buf.map(x => JSON.stringify(x)).join('\n') + '\n');
    this.buf = [];
  }
  markSent(n) { this.sent = n; fs.writeFileSync(this.file('state.json'), JSON.stringify({ sent: n })); }
  load() {
    const c = process.cpuUsage(this.cpu), ms = Date.now() - this.since;
    return `${((c.user + c.system) / 10 / ms).toFixed(2)}% of one core, ${(process.memoryUsage().rss / 1e6).toFixed(0)} MB`;
  }
}

// Any flight without a known release is still saved. If the board was only out
// of reach, what was flown since the release is moved into the released flight.
const spares = () => fs.readdirSync(DIR).filter(n => n.startsWith(SPARE)).sort();
function newSpare() {
  for (const old of spares().slice(0, 1 - SPARES)) fs.rmSync(path.join(DIR, old), { recursive: true, force: true });
  return new Flight({ id: SPARE + new Date().toISOString().replace(/\D/g, '').slice(0, 14), o: 'not', d: 'released' });
}
function adopt(info, spare) {
  const dir = path.join(DIR, info.id), from = spare ? spare.dir : path.join(DIR, spares().at(-1) || 'none');
  if (spare) spare.flush();
  if (fs.existsSync(path.join(dir, 'rec.jsonl')) || !fs.existsSync(path.join(from, 'rec.jsonl'))) return new Flight(info);
  let kept = 0;
  fs.mkdirSync(dir, { recursive: true });
  for (const name of ['rec.jsonl', 'live.jsonl']) {
    let since = false;
    const lines = fs.readFileSync(path.join(from, name), 'utf8').split('\n').filter(l => {
      if (!since && l) { try { since = JSON.parse(l).w >= info.released_at; } catch { /* a cut line */ } }
      return l && since;
    });
    if (lines.length) fs.writeFileSync(path.join(dir, name), lines.join('\n') + '\n');
    kept += lines.length;
  }
  const f = new Flight(info);
  if (!kept) return f;
  if (spare) for (const k of ['base', 't0', 'seg0', 'lastSeg', 'lastRec', 'lastLive']) f[k] = spare[k];    // the same clock goes on
  log('The part flown since the release was already saved here and is used');
  fs.rmSync(from, { recursive: true, force: true });
  return f;
}

class Recorder {
  constructor(link, sim) {
    this.link = link; this.sim = sim; this.state = { sim: false, title: '' }; this.flight = null; this.busy = false; this.timer = null; this.trouble = ''; this.asked = false;
    sim.on('state', s => { const news = s.sim !== this.state.sim || s.title !== this.state.title; this.state = s; if (s.title && news) log(`Aircraft: ${s.title}`); if (news) this.soon(); });
    sim.on('sample', (x, urgent) => { if (!this.flight) this.unassigned(x, urgent); else if (this.flight.sample(x, urgent)) this.soon(); });
    sim.on('frame', f => { const to = this.flight || this.spare; if (to) to.frame(f); });
    setInterval(() => { const to = this.flight || this.spare; if (to) to.flush(); }, args.replay ? 100 : 2000);
    this.soon();
  }
  soon() { if (!this.busy) { clearTimeout(this.timer); this.timer = setTimeout(() => this.talk(), 0); } }

  // Flying without a released flight: say so clearly, and save it anyway.
  unassigned(x, urgent) {
    const still = x.og && !x.eng && x.gs < 0.5;       // whatever the brake: MSFS shows a parked aircraft in its menu
    if (!this.spare || this.spare.done) {
      if (still || (Math.abs(x.lat) < 0.05 && (Math.abs(x.lon) < 0.05 || Math.abs(x.lon - 90) < 0.05))) return;
      this.spare = newSpare();
    }
    if (this.asked && !this.spare.warned) {      // not before the board has answered, or failed to
      this.spare.warned = true;
      log('*** NO RELEASED FLIGHT: this flight will NOT count for the company. ***');
      log(this.trouble ? `*** The board can't be reached (${this.trouble}). ***` : '*** Press "Release flight" on the board before you leave the gate. ***');
      log(`    It is saved in ${this.spare.dir}`);
    }
    this.spare.sample(x, urgent);
    this.spare.parked = still ? this.spare.parked ?? x.t : null;
    if (still && x.t - this.spare.parked > 60) { this.spare.flush(); this.spare.done = true; log('Parked. This flight was saved, but it belongs to no leg'); }
  }

  async talk() {
    if (this.busy) return;
    this.busy = true;
    let wait = this.state.sim ? READY_MS : IDLE_MS;
    try {
      const f = this.flight;
      let a;
      if (f && f.sent < f.live.length) {
        const upto = Math.min(f.live.length, f.sent + BATCH);
        a = await this.link.call('POST', '/api/acars/live', { flight: f.id, from: f.sent, seq: upto, sim: this.state.sim, title: this.state.title, samples: f.live.slice(f.sent, upto) });
        f.markSent(upto);
      } else {
        a = await this.link.call('GET', `/api/acars/flight?sim=${this.state.sim ? 1 : 0}&title=${encodeURIComponent(this.state.title)}`);
      }
      if (this.trouble) { log('The board answers again'); this.trouble = ''; }
      this.follow(a);
      const g = this.flight;
      if (g && a.flight && a.flight.id === g.id) {          // also when nothing new was sent: it may have restarted long after the simulator closed
        if (a.seq < g.sent) { log('The board restarted: sending it the missing part of the flight again'); g.markSent(a.seq); }
        if (g.sent < g.live.length) wait = 0;
      }
      if (a.want_recording && this.flight && a.flight && a.flight.id === this.flight.id) {
        this.flight.flush();
        const gz = zlib.gzipSync(fs.readFileSync(this.flight.file('rec.jsonl')));
        log(`Parked: sending the recording (${(gz.length / 1000).toFixed(0)} kB). ACARS used ${this.flight.load()}`);
        this.follow(await this.link.call('POST', `/api/acars/recording?flight=${this.flight.id}`, gz, 'application/gzip'));
      }
    } catch (e) {
      const why = e.message === 'fetch failed' ? `no answer from ${this.link.base}: is the board running?`
        : e.message.endsWith('answered 404') ? `${this.link.base} is an older version without ACARS` : e.message;
      if (why !== this.trouble) { log(`*** Board: ${why}${this.flight ? ' (the flight is still being saved here)' : ''} ***`); this.trouble = why; }
      wait = args.replay ? 300 : e.refused ? 60000 : 15000;
    }
    this.busy = false; this.asked = true;
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.talk(), wait);
  }

  follow(a) {
    const id = a.flight && a.flight.id;
    if (this.flight && this.flight.id !== id) { this.flight.flush(); log(`Flight ${this.flight.name} closed`); this.flight = null; }
    if (id && !this.flight) { this.flight = adopt(a.flight, this.spare); this.spare = null; log(`Flight ${this.flight.name} released: recording`); }
    const idle = !id && this.state.sim && this.state.title;
    if (idle && !this.idle) log('Ready. Waiting for "Release flight" on the board');
    this.idle = idle;
    if (a.phase && a.phase !== this.phase) log(`  ${a.phase}`);
    this.phase = a.phase;
  }
}

// Only one recorder at a time.
const lock = net.createServer();
lock.on('error', () => { if (!process.env.NWC_START) console.log('NWC ACARS is already running.'); process.exit(3); });
lock.listen(`\\\\.\\pipe\\${args.pipe}`, () => {
  const board = boardAddress(), link = new Link(board);
  log(`NWC ACARS started, board ${board}`);
  const sim = args.replay ? new (require('./replay').Replay)(args.replay, Number(args.speed), args.now) : new (require('./sim').Sim)(log);
  const rec = new Recorder(link, sim);
  sim.start(rec);
  const bye = () => { const f = rec.flight || rec.spare; if (f) f.flush(); sim.stop(); process.exit(0); };
  process.on('SIGINT', bye); process.on('SIGTERM', bye); process.on('SIGHUP', bye);
});

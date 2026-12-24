// The MSFS connection against a fake simulator (npm test). No MSFS needed.
'use strict';
const test = require('node:test'), assert = require('node:assert');
const { EventEmitter } = require('events');
const real = require('node-simconnect');

class FakeSim extends EventEmitter {
  constructor(unknown) { super(); this.unknown = unknown; this.defs = {}; this.asked = {}; this.sent = 0; this.closed = false; this.refused = []; }
  addToDataDefinition(id, name) {
    (this.defs[id] ||= []);
    this.sent += 1;
    if (this.unknown.includes(name)) this.refused.push(this.sent); else this.defs[id].push(name);
    return this.sent;
  }
  requestDataOnSimObject(id, def, obj, period, flags) { this.asked[id] = { period, flags }; return ++this.sent; }
  subscribeToSystemEvent(id, name) { this.system = [id, name]; return ++this.sent; }
  close() { this.closed = true; this.emit('close'); }
  live(name) { return Object.keys(this.defs).map(Number).filter(i => this.defs[i].includes(name) && this.asked[i].period !== real.SimConnectPeriod.NEVER); }
  push(name, values) {                   // send one block of data for the group that holds this variable
    for (const id of this.live(name)) {
      const v = this.defs[id].map(n => values[n] ?? 0);
      this.emit('simObjectData', { requestID: id, data: { readFloat64: () => v.shift(), readString256: () => 'PMDG 737-800BCF\0junk' } });
    }
  }
}

const opened = [];
let unknown = [], down = false;
require.cache[require.resolve('node-simconnect')].exports = { ...real,
  open: async () => { if (down) throw new Error(''); const handle = new FakeSim(unknown); opened.push(handle); return { recvOpen: { applicationName: 'Fake' }, handle }; } };
const { Sim, SimClock } = require('./sim');
const tick = () => new Promise(r => setImmediate(r));
const AIR = { 'PLANE LATITUDE': 50, 'PLANE LONGITUDE': 8, 'PLANE ALT ABOVE GROUND MINUS CG': 500, 'GROUND VELOCITY': 140,
  'FUEL TOTAL QUANTITY WEIGHT': 9000, 'TOTAL WEIGHT': 60000, 'SIMULATION RATE': 1, 'ZULU TIME': 1000 };

test('samples, switches, landing frames and reconnecting', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  unknown = ['AMBIENT WIND VELOCITY', 'LIGHT STROBE'];
  const samples = [], frames = [], states = [], sim = new Sim(() => {});
  sim.on('sample', (x, urgent) => samples.push([x, urgent])); sim.on('frame', f => frames.push(f)); sim.on('state', s => states.push(s));
  sim.start(); await tick();
  const h = opened[0];
  for (let i = 0; i < h.refused.length; i++) h.emit('exception', { sendId: h.refused[i], exceptionName: 'NAME_UNRECOGNIZED' });
  assert.equal(h.live('PLANE LATITUDE').length, 1);       // exactly one group of each kind is left running
  assert.equal(h.live('BRAKE PARKING POSITION').length, 1);
  h.push('TITLE', {});
  assert.equal(states.at(-1).title, 'PMDG 737-800BCF');

  h.push('BRAKE PARKING POSITION', { 'GENERAL ENG COMBUSTION:1': 1, 'GENERAL ENG COMBUSTION:2': 1, 'LIGHT LANDING': 1 });
  h.push('PLANE LATITUDE', AIR);
  let [x, urgent] = samples.at(-1);
  assert.deepEqual([x.lat, x.lon, x.fuel, x.gw, x.gs, x.og, x.eng, x.ldg, x.wind, x.stb, urgent], [50, 8, 9000, 60000, 140, 0, 2, 1, null, undefined, false]);

  h.push('G FORCE', { 'G FORCE': 1.3, 'SIM ON GROUND': 1 });   // below 1,000 ft: frames are on
  assert.deepEqual([frames.length, frames[0].g, frames[0].og], [1, 1.3, 1]);
  h.push('BRAKE PARKING POSITION', { 'SIM ON GROUND': 1, 'GENERAL ENG COMBUSTION:1': 1, 'GENERAL ENG COMBUSTION:2': 1 });
  assert.deepEqual([samples.at(-1)[0].og, samples.at(-1)[1]], [1, true]);  // the touchdown is reported at once
  h.push('PLANE LATITUDE', { ...AIR, 'PLANE ALT ABOVE GROUND MINUS CG': 0, 'GROUND VELOCITY': 10, 'ZULU TIME': 1001 });
  assert.equal(h.live('G FORCE').length, 0);              // taxiing: frames are off again

  h.emit('quit'); h.emit('close'); h.emit('error', new Error('late'));    // one exit, three signals
  assert.equal(states.at(-1).sim, false);
  t.mock.timers.tick(5000); await tick();
  t.mock.timers.tick(5000); await tick();
  assert.equal(opened.length, 2);                         // one new connection, not three
  opened[1].push('BRAKE PARKING POSITION', {}); opened[1].push('PLANE LATITUDE', { ...AIR, 'ZULU TIME': 5000 });
  assert.equal(samples.at(-1)[0].seg, 2);
  assert.ok(samples.at(-1)[0].t < 5);                     // the time away isn't flight time
  sim.stop();
  t.mock.timers.tick(20000); await tick();
  assert.equal(opened.length, 2);
});

test('clock: acceleration counts, pauses, clock changes and midnight do not', () => {
  const k = new SimClock(); let w = 0, z = 86390;
  k.tick(w, z, 1);
  for (let i = 0; i < 20; i++) { w += 1000; z = (z + 1) % 86400; k.tick(w, z, 1); }
  assert.equal(k.t, 20);
  for (let i = 0; i < 10; i++) { w += 1000; z += 4; k.tick(w, z, 4); }
  assert.equal(k.t, 60);
  w += 1000; z += 7200; k.tick(w, z, 1); assert.ok(k.t <= 65);
  const t = k.t; k.paused = true; w += 60000; k.tick(w, z, 1); assert.equal(k.t, t);
});

test('says once that it waits for MSFS, and again after MSFS has closed', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const said = [], waits = () => said.filter(x => x.includes('waiting for MSFS')).length, sim = new Sim(x => said.push(x));
  down = true; unknown = [];
  sim.start(); await tick();
  for (let i = 0; i < 5; i++) { t.mock.timers.tick(5000); await tick(); }
  assert.equal(waits(), 1);
  down = false; t.mock.timers.tick(5000); await tick();
  assert.ok(said.at(-1).startsWith('Connected to'));
  down = true; opened.at(-1).emit('quit');
  for (let i = 0; i < 3; i++) { t.mock.timers.tick(5000); await tick(); }
  assert.equal(waits(), 2);
  down = false; sim.stop();
});

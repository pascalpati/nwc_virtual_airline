// The connection to MSFS, on simrate-control's pattern: one SimConnect
// connection over the local pipe, and the simulator pushes the data. Only
// reads; it never sends a command to the simulator.
//
// Emits: 'sample' (once a second, and at once when a switch changes),
//        'frame'  (every simulated frame near the ground),
//        'state'  ({ sim, title })
'use strict';
const { EventEmitter } = require('events');
const { open, Protocol, SimConnectPeriod, SimConnectDataType, SimConnectConstants } = require('node-simconnect');

const RETRY_MS = 5000;
const CHANGED = 1;                       // DATA_REQUEST_FLAG_CHANGED
const LOW_FT = 1000;

const SLOW = [
  ['lat', 'PLANE LATITUDE', 'degrees'], ['lon', 'PLANE LONGITUDE', 'degrees'],
  ['alt', 'PLANE ALTITUDE', 'feet'], ['agl', 'PLANE ALT ABOVE GROUND MINUS CG', 'feet'],
  ['gs', 'GROUND VELOCITY', 'knots'], ['ias', 'AIRSPEED INDICATED', 'knots'], ['vs', 'VERTICAL SPEED', 'feet per minute'],
  ['fuel', 'FUEL TOTAL QUANTITY WEIGHT', 'kilograms'], ['gw', 'TOTAL WEIGHT', 'kilograms'],
  ['rate', 'SIMULATION RATE', 'number'], ['zulu', 'ZULU TIME', 'seconds'], ['slew', 'IS SLEW ACTIVE', 'bool'],
  ['hdg', 'PLANE HEADING DEGREES TRUE', 'degrees'], ['bank', 'PLANE BANK DEGREES', 'degrees'], ['pitch', 'PLANE PITCH DEGREES', 'degrees'],
  ['qnh', 'KOHLSMAN SETTING MB:1', 'millibars'], ['wind', 'AMBIENT WIND VELOCITY', 'knots'], ['wdir', 'AMBIENT WIND DIRECTION', 'degrees'],
];
const SWITCHES = [
  ['og', 'SIM ON GROUND', 'bool'], ['pb', 'BRAKE PARKING POSITION', 'bool'],
  ['e1', 'GENERAL ENG COMBUSTION:1', 'bool'], ['e2', 'GENERAL ENG COMBUSTION:2', 'bool'],
  ['e3', 'GENERAL ENG COMBUSTION:3', 'bool'], ['e4', 'GENERAL ENG COMBUSTION:4', 'bool'],
  ['gear', 'GEAR HANDLE POSITION', 'bool'], ['flaps', 'FLAPS HANDLE INDEX', 'number'],
  ['nav', 'LIGHT NAV', 'bool'], ['bcn', 'LIGHT BEACON', 'bool'], ['stb', 'LIGHT STROBE', 'bool'], ['ldg', 'LIGHT LANDING', 'bool'],
  ['stall', 'STALL WARNING', 'bool'], ['over', 'OVERSPEED WARNING', 'bool'],
];
const FRAME = [
  ['g', 'G FORCE', 'gforce'], ['vs', 'VERTICAL SPEED', 'feet per minute'], ['agl', 'PLANE ALT ABOVE GROUND MINUS CG', 'feet'],
  ['bank', 'PLANE BANK DEGREES', 'degrees'], ['pitch', 'PLANE PITCH DEGREES', 'degrees'],
  ['ias', 'AIRSPEED INDICATED', 'knots'], ['gs', 'GROUND VELOCITY', 'knots'],
  ['lat', 'PLANE LATITUDE', 'degrees'], ['lon', 'PLANE LONGITUDE', 'degrees'], ['og', 'SIM ON GROUND', 'bool'],
];
const ESSENTIAL = ['lat', 'lon', 'fuel', 'gw', 'zulu', 'og', 'pb'];
const TITLE_ID = 90;

// Elapsed simulator seconds. Follows the simulator's clock, so time
// acceleration counts; pauses and changes of the time of day don't.
class SimClock {
  constructor() { this.t = 0; this.wall = null; this.zulu = null; this.rate = 1; this.paused = false; }
  tick(wall, zulu, rate) {
    if (this.wall !== null && !this.paused) {
      const dw = Math.max(0, (wall - this.wall) / 1000), dz = (((zulu - this.zulu) % 86400) + 86400) % 86400;
      const top = Math.max(rate, this.rate);
      this.t += dz <= dw * top * 1.5 + 2 ? dz : Math.min(dw, 2) * rate;
    }
    this.wall = wall; this.zulu = zulu; this.rate = rate;
    return this.t;
  }
  between(wall) {                        // time inside the current second, for frames and switches
    if (this.wall === null || this.paused) return this.t;
    return this.t + Math.min(Math.max(0, (wall - this.wall) / 1000), 1) * this.rate;
  }
  breakOff() { this.wall = null; }       // a gap: the missing time isn't counted
}

class Sim extends EventEmitter {
  constructor(log) {
    super();
    this.log = log; this.clock = new SimClock(); this.seg = 0; this.title = '';
    this.handle = null; this.timer = null; this.missing = new Set(); this.stopped = false; this.waiting = false;
  }

  start() { this._connect(); }
  stop() { this.stopped = true; clearTimeout(this.timer); if (this.handle) this.handle.close(); }

  async _connect() {
    this.timer = null;
    try {
      const { recvOpen, handle } = await open('NWC ACARS', Protocol.KittyHawk);
      this.handle = handle; this.waiting = false;
      this.seg += 1;
      this.slow = null; this.sw = null; this.low = false; this.defs = {}; this.adds = new Map(); this.nextId = 1;
      this.log(`Connected to ${recvOpen.applicationName}`);
      handle.on('simObjectData', d => { if (handle === this.handle) { try { this._data(d); } catch (e) { this.log(`Unreadable data: ${e.message}`); } } });
      handle.on('event', e => { if (e.clientEventId === 1) { this.clock.paused = e.data !== 0; } });
      handle.on('exception', e => this._exception(e));
      handle.on('quit', () => this._lost(handle, 'The simulator closed'));
      handle.on('close', () => this._lost(handle, 'The connection to the simulator closed'));
      handle.on('error', e => this._lost(handle, `Connection error: ${e.message}`));
      handle.subscribeToSystemEvent(1, 'Pause_EX1');
      this._define('slow'); this._define('switches');
      handle.addToDataDefinition(TITLE_ID, 'TITLE', null, SimConnectDataType.STRING256);
      handle.requestDataOnSimObject(TITLE_ID, TITLE_ID, SimConnectConstants.OBJECT_ID_USER, SimConnectPeriod.SECOND, CHANGED);
      this.emit('state', { sim: true, title: this.title });
    } catch (e) {
      if (!this.waiting) { this.waiting = true; this.log('ACARS is running and waiting for MSFS. It connects by itself when the simulator has loaded'); }
      this._retry();                     // the simulator isn't running yet
    }
  }

  // Quit, close and error can all arrive for one exit: only the first counts.
  _lost(handle, why) {
    if (handle !== this.handle) return;
    this.handle = null;
    this.log(why);
    try { handle.close(); } catch { /* already closed */ }
    this.slow = null; this.sw = null; this.title = ''; this.clock.breakOff(); this.clock.paused = false;
    this.emit('state', { sim: false, title: '' });
    this._retry();
  }

  _retry() { if (!this.timer && !this.stopped) this.timer = setTimeout(() => this._connect(), RETRY_MS); }

  // A variable the simulator doesn't know would shift all later values, so a
  // refused one is taken out and the group is defined again without it.
  _define(name) {
    const h = this.handle, old = this.defs[name], id = this.nextId++;
    if (old) h.requestDataOnSimObject(old.id, old.id, SimConnectConstants.OBJECT_ID_USER, SimConnectPeriod.NEVER);
    const vars = { slow: SLOW, switches: SWITCHES, frame: FRAME }[name].filter(v => !this.missing.has(v[1]));
    for (const v of vars) this.adds.set(h.addToDataDefinition(id, v[1], v[2], SimConnectDataType.FLOAT64), { name, v });
    this.defs[name] = { id, vars };
    const [period, flag] = { slow: [SimConnectPeriod.SECOND, 0], switches: [SimConnectPeriod.SIM_FRAME, CHANGED],
      frame: [SimConnectPeriod.SIM_FRAME, 0] }[name];
    h.requestDataOnSimObject(id, id, SimConnectConstants.OBJECT_ID_USER, period, flag);
  }

  _exception(e) {
    const bad = this.adds.get(e.sendId);
    if (!bad) { this.log(`SimConnect: ${e.exceptionName || e.exception}`); return; }
    if (this.missing.has(bad.v[1])) return;             // refused in an earlier definition too
    this.missing.add(bad.v[1]);
    this.log(`The simulator doesn't provide ${bad.v[1]}${ESSENTIAL.includes(bad.v[0]) ? ' (needed: flights can\'t be recorded)' : ''}`);
    if (this.handle) for (const n of Object.keys(this.defs)) this._define(n);
  }

  _data(d) {
    if (d.requestID === TITLE_ID) {
      this.title = d.data.readString256().replace(/\0.*$/s, '').trim();
      this.emit('state', { sim: true, title: this.title });
      return;
    }
    const name = Object.keys(this.defs).find(n => this.defs[n].id === d.requestID);
    if (!name) return;                   // an older definition
    const x = {}, now = Date.now();
    for (const v of this.defs[name].vars) x[v[0]] = d.data.readFloat64();
    if (name === 'slow') {
      this.clock.tick(now, x.zulu, x.rate);
      this.slow = x;
      this._sample(now, this.clock.t, false);
      this._setLow(this.sw && (x.agl < LOW_FT) && (!this.sw.og || x.gs > 30));
    } else if (name === 'switches') {
      const was = this.sw;
      this.sw = x;
      const key = s => `${s.og}${s.pb}${engines(s)}`;
      if (was && key(was) !== key(x)) this._sample(now, this.clock.between(now), true);
    } else {
      this.emit('frame', { k: 'f', t: r(this.clock.between(now), 3), g: r(x.g, 3), vs: r(x.vs), agl: r(x.agl, 1), bank: r(x.bank, 1),
        pitch: r(x.pitch, 1), ias: r(x.ias), gs: r(x.gs), lat: r(x.lat, 6), lon: r(x.lon, 6), og: x.og ? 1 : 0 });
    }
  }

  _setLow(low) {
    if (!!low === this.low) return;
    this.low = !!low;
    if (this.low) { this._define('frame'); return; }
    const id = this.defs.frame.id;
    delete this.defs.frame;
    this.handle.requestDataOnSimObject(id, id, SimConnectConstants.OBJECT_ID_USER, SimConnectPeriod.NEVER);
  }

  _sample(now, t, urgent) {
    const s = this.slow, w = this.sw;
    if (!s || !w) return;
    this.emit('sample', { k: 's', t: r(t, 2), w: Math.round(now / 1000), seg: this.seg,
      lat: r(s.lat, 6), lon: r(s.lon, 6), alt: r(s.alt), agl: r(s.agl, 1), gs: r(s.gs, 1), ias: r(s.ias), vs: r(s.vs),
      fuel: r(s.fuel, 1), gw: r(s.gw), rate: s.rate, slew: s.slew ? 1 : 0, og: w.og ? 1 : 0, pb: w.pb ? 1 : 0, eng: engines(w),
      hdg: r(s.hdg), bank: r(s.bank, 1), pitch: r(s.pitch, 1), qnh: r(s.qnh), wind: r(s.wind), wdir: r(s.wdir), zulu: r(s.zulu),
      gear: w.gear, flaps: w.flaps, nav: w.nav, bcn: w.bcn, stb: w.stb, ldg: w.ldg, stall: w.stall, over: w.over }, urgent);
  }
}

const engines = w => (w.e1 ? 1 : 0) + (w.e2 ? 1 : 0) + (w.e3 ? 1 : 0) + (w.e4 ? 1 : 0);
const r = (x, n = 0) => (x === undefined ? null : Math.round(x * 10 ** n) / 10 ** n);

module.exports = { Sim, SimClock };

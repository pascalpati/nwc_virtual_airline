// Plays a recording as if it came from MSFS (tests). Starts once a flight is
// released. A line {"k":"gap"} stands for a simulator restart.
'use strict';
const { EventEmitter } = require('events');
const fs = require('fs');

class Replay extends EventEmitter {
  constructor(file, speed, now) { super(); this.now = now; this.lines = fs.readFileSync(file, 'utf8').split('\n').filter(Boolean).map(JSON.parse); this.speed = speed; }
  stop() { clearTimeout(this.timer); }
  start(rec) {
    this.emit('state', { sim: true, title: 'Replay 737-800BCF' });
    const go = i => {
      if (!rec.flight && !this.now) { this.timer = setTimeout(() => go(i), 50); return; }
      const t0 = this.lines[i] && this.lines[i].t;
      while (i < this.lines.length && this.lines[i].k !== 'gap' && this.lines[i].t <= t0 + this.speed * 0.05) {
        const x = { ...this.lines[i], w: Date.now() / 1000 }, p = this.prev;
        if (x.k === 'f') this.emit('frame', x);
        else { this.emit('sample', x, !!p && (p.og !== x.og || p.pb !== x.pb || p.eng !== x.eng)); this.prev = x; }
        i += 1;
      }
      if (i < this.lines.length && this.lines[i].k === 'gap') i += 1;
      if (i < this.lines.length) this.timer = setTimeout(() => go(i), 50);
    };
    go(0);
  }
}
module.exports = { Replay };

// Requests to the dispatch board. A cloud board is private: the Google sign-in
// gcloud already has on this PC gives short-lived passes. Nothing is stored.
'use strict';
const { exec } = require('child_process');

const TOKEN_MS = 45 * 60 * 1000;

class Link {
  constructor(board) {
    this.base = board.replace(/\/+$/, '');
    const u = new URL(this.base);
    this.local = ['localhost', '127.0.0.1'].includes(u.hostname);
    if (!this.local && u.protocol !== 'https:') throw new Error('the board address must start with https://');
    this.token = null; this.tokenAt = 0; this.asking = null;
  }

  pass(fresh) {
    if (this.local) return Promise.resolve(null);
    if (!fresh && this.token && Date.now() - this.tokenAt < TOKEN_MS) return Promise.resolve(this.token);
    this.asking ||= new Promise((ok, fail) => exec('gcloud auth print-identity-token', { timeout: 60000, windowsHide: true }, (e, out) => {
      if (e || !out.trim()) return fail(new Error('no Google sign-in: run "gcloud auth login" once'));
      this.token = out.trim(); this.tokenAt = Date.now();
      ok(this.token);
    })).finally(() => { this.asking = null; });
    return this.asking;             // one question at a time, whoever asks
  }

  async call(method, path, body, type = 'application/json') {
    for (const fresh of [false, true]) {
      const pass = await this.pass(fresh), headers = {};
      if (pass) headers.Authorization = `Bearer ${pass}`;
      if (body !== undefined) headers['Content-Type'] = type;
      const res = await fetch(this.base + path, { method, headers, redirect: 'error', signal: AbortSignal.timeout(60000),
        body: body === undefined ? undefined : Buffer.isBuffer(body) ? body : JSON.stringify(body) });
      if ((res.status === 401 || res.status === 403) && !fresh && !this.local) continue;     // the pass ran out
      if (res.status === 401 || res.status === 403) throw new Error('the board refused this Google account');
      const text = await res.text();
      let j;
      try { j = JSON.parse(text); } catch { throw new Error(`the board answered ${res.status}`); }
      if (!res.ok) throw Object.assign(new Error(j.error || `the board answered ${res.status}`), { refused: res.status < 500 });
      return j;
    }
  }
}

module.exports = { Link };

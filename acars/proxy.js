// Opens the private cloud board on this PC, at http://127.0.0.1:8767. Every
// request gets the Google pass of link.js, renewed without a gap; when the
// board can't be reached the page says why and tries again by itself.
'use strict';
const http = require('http'), https = require('https');

const HOP = ['connection', 'keep-alive', 'proxy-connection', 'transfer-encoding', 'upgrade', 'te', 'trailer', 'authorization'];
const esc = s => String(s).replace(/[&<>"]/g, c => `&#${c.charCodeAt(0)};`);

function page(why) {
  return `<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="5"><title>NWC</title>
<body style="background:#12181d;color:#dfe7ec;font:16px system-ui;padding:15vh 10vw"><h2>The board can't be reached yet</h2>
<p>${esc(why)}</p><p>This page tries again every 5 seconds.</p>`;
}

function send(link, pass, req, body) {
  const u = new URL(link.base), tls = u.protocol === 'https:';
  const headers = Object.fromEntries(Object.entries(req.headers).filter(([k]) => !HOP.includes(k)));
  Object.assign(headers, { host: u.host, 'content-length': body.length });
  if (pass) headers.authorization = `Bearer ${pass}`;
  return new Promise((ok, fail) => {
    const out = (tls ? https : http).request({ host: u.hostname, port: u.port || (tls ? 443 : 80), method: req.method, path: req.url, headers, timeout: 120000 }, ok);
    out.on('timeout', () => out.destroy(new Error('no answer within 2 minutes')));
    out.on('error', fail);
    out.end(body);
  });
}

function proxy(link) {
  const server = http.createServer(async (req, res) => {
    // Only pages of this address may use it: other websites open in the browser may not.
    const mine = ['127.0.0.1', 'localhost'].map(h => `${h}:${server.address().port}`), from = req.headers.origin;
    if (!mine.includes(req.headers.host) || (from && !mine.some(m => from === `http://${m}`))) { res.writeHead(403); return res.end('not allowed'); }
    if (req.url === '/nwc-start') { res.writeHead(200, { 'content-type': 'text/plain' }); return res.end('nwc'); }
    try {
      const parts = [];
      for await (const p of req) parts.push(p);
      const body = Buffer.concat(parts);
      let a = await send(link, await link.pass(false), req, body);
      if ((a.statusCode === 401 || a.statusCode === 403) && !link.local) {      // the pass ran out
        a.resume();
        a = await send(link, await link.pass(true), req, body);
      }
      const headers = Object.fromEntries(Object.entries(a.headers).filter(([k]) => !HOP.includes(k)));
      res.writeHead(a.statusCode, headers);
      a.on('error', () => res.destroy());
      a.pipe(res);
    } catch (e) {
      const why = ['ENOTFOUND', 'EAI_AGAIN', 'ENETUNREACH'].includes(e.code) ? 'No internet connection.' : e.message;
      if (res.headersSent) return res.destroy();
      const api = req.url.startsWith('/api/');
      res.writeHead(502, { 'content-type': api ? 'application/json' : 'text/html; charset=utf-8', 'cache-control': 'no-store' });
      res.end(api ? JSON.stringify({ error: `The board can't be reached: ${why}` }) : page(why));
    }
  });
  return server;
}

module.exports = { proxy };

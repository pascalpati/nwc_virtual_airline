'use strict';
const test = require('node:test'), assert = require('node:assert'), http = require('http');
const { proxy } = require('./proxy');
const listen = s => new Promise(ok => s.listen(0, '127.0.0.1', () => ok(s.address().port)));
const get = (port, path, headers = {}, method = 'GET', body = '') => new Promise((ok, fail) => {
  const r = http.request({ host: '127.0.0.1', port, path, method, headers }, async a => { let t = ''; for await (const c of a) t += c; ok({ code: a.statusCode, text: t, headers: a.headers }); });
  r.on('error', fail); r.end(body);
});

test('the board opens through the PC, with a renewed pass and only for its own page', async t => {
  const seen = [];
  const board = http.createServer(async (req, res) => {
    let b = ''; for await (const c of req) b += c;
    seen.push([req.method, req.url, req.headers.authorization, b]);
    if (req.headers.authorization !== 'Bearer new') { res.writeHead(401); return res.end(); }
    res.writeHead(200, { 'content-type': 'application/json' }); res.end('{"ok":1}');
  });
  const up = await listen(board), asked = [];
  let now = 'old';
  const link = { base: `http://127.0.0.1:${up}`, local: false, pass: async fresh => { asked.push(fresh); if (fresh) now = 'new'; return now; } };
  const p = proxy(link), port = await listen(p);
  t.after(() => { p.close(); board.close(); p.closeAllConnections(); board.closeAllConnections(); });

  let a = await get(port, '/api/x?y=1', { authorization: 'Bearer browser' }, 'POST', '{"a":2}');
  assert.deepEqual([a.code, a.text], [200, '{"ok":1}']);
  assert.deepEqual(asked, [false, true]);
  assert.deepEqual(seen, [['POST', '/api/x?y=1', 'Bearer old', '{"a":2}'], ['POST', '/api/x?y=1', 'Bearer new', '{"a":2}']]);

  assert.equal((await get(port, '/', { host: 'evil.example' })).code, 403);
  assert.equal((await get(port, '/', { origin: 'https://evil.example' })).code, 403);
  assert.equal((await get(port, '/', { origin: `http://127.0.0.1:${port}` })).code, 200);
  assert.equal(seen.length, 3);

  link.pass = async () => { throw new Error('no Google sign-in <x>'); };
  a = await get(port, '/');
  assert.equal(a.code, 502); assert.match(a.text, /no Google sign-in &#60;x&#62;/); assert.match(a.text, /http-equiv="refresh"/);
  a = await get(port, '/api/x');
  assert.match(JSON.parse(a.text).error, /no Google sign-in/);
});

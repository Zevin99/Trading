// The page reader against made-up Tradovate-style pages (node tests/tvread_check.js; needs Playwright).
const {chromium} = require('playwright'), fs = require('fs'), path = require('path'), assert = require('assert');
const js = fs.readFileSync(path.join(__dirname, '..', 'ui', 'tvread.js'), 'utf8');
const col = (l, v) => `<div class="col"><label class="label text-muted">${l}</label><div class="v">${v} <small class="currency">usd</small></div></div>`;
const top = (e, o, x = '') => `<div class="account-selector"><button><span>MFFUEVBLD25K81234</span></button></div><div class="hdr">${col('Equity', e)}${col('Total P/L', '9.99')}${col('Open P/L', o)}</div>${x}`;
const table = '<table><tr><th>Symbol</th><th>Open P/L</th><th>Equity</th></tr><tr><td>MNQH7</td><td>55.00</td><td>1.00</td></tr></table>';
(async () => {
  const b = await chromium.launch(), p = await b.newPage(); let html = '';
  await p.route('**/*', r => r.fulfill({ contentType: 'text/html; charset=utf-8', body: html }));
  const read = async (h, host = 'trader.tradovate.com') => { html = '<body>' + h; await p.goto('https://' + host + '/trader'); const r = await p.evaluate(js); return r && JSON.parse(r); };
  assert.deepEqual(await read(top('$25,123.50', '-12.50')), { login: false, equity: 25123.5, open: -12.5, acct: '1234' });
  assert.deepEqual(await read(table + top('25,000.00', '($40.00)', table)), { login: false, equity: 25000, open: -40, acct: '1234' });
  assert.equal((await read(top('$25,000.00', '\u22127.00'))).open, -7);
  assert.equal((await read(table)).equity, null);
  assert.equal((await read(`<div style="display:none">${top('1.00', '0.00')}</div>`)).equity, null);
  const l = await read('<form><input name=u value="me@x.com"><input type=password value="secret"></form>'); assert.deepEqual(l, { login: true, equity: null, open: null, acct: '' });
  assert.ok(!JSON.stringify(l).includes('secret')); assert.equal(await read(top('1.00', '0.00'), 'evil.com'), '');
  assert.ok(!/\.click\(|dispatchEvent|\.value\b|cookie\b[^s]|localStorage|fetch\(|XMLHttpRequest|WebSocket/.test(js.replace(/^\/\/.*$/gm, '')), 'the reader must only read');
  await b.close(); console.log('tradovate page reader: all checks passed');
})().catch(e => { console.error(e); process.exit(1); });

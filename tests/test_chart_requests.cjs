// Set BSX_CHART_API to the packaged static/js/modules/api-manager.js before running node --test.
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

function priceAPI(fetch) {
  const context = {
    AbortSignal,
    config: {},
    window: {},
    document: { addEventListener() {} },
    fetch,
  };
  const source = readFileSync(process.env.BSX_CHART_API, 'utf8');
  vm.runInNewContext(source, context);
  return context.window.Api;
}

function response(data) {
  return { ok: true, json: async () => ({ data }) };
}

test('one provider failure leaves other coins and subsequent retries available', async () => {
  const requests = [];
  const api = priceAPI(async (url, request) => {
    const { coins, days } = JSON.parse(request.body);
    requests.push([url, coins, days]);
    if (requests.length === 1) return { ok: false, status: 503 };
    return response({ [coins]: [[1, 100], [2, 110]] });
  });
  await assert.rejects(api.fetchHistoricalData('XMR', 'day'), /503/);
  assert.deepEqual((await api.fetchHistoricalData('XBT', 'day')).XBT, [[1, 100], [2, 110]]);
  assert.deepEqual((await api.fetchHistoricalData('XMR', 'day')).XMR, [[1, 100], [2, 110]]);
  assert.deepEqual(requests, [
    ['/json/coinhistory', 'XMR', 1],
    ['/json/coinhistory', 'XBT', 1],
    ['/json/coinhistory', 'XMR', 1],
  ]);
});

test('deduplicates identical history without blocking other ranges', async () => {
  const pending = new Map();
  let requests = 0;
  const api = priceAPI((url, request) => {
    requests++;
    const { days } = JSON.parse(request.body);
    return new Promise(resolve => pending.set(days, resolve));
  });
  const first = api.fetchHistoricalData('XBT', 'sixMonths');
  const duplicate = api.fetchHistoricalData('XBT', 'sixMonths');
  const year = api.fetchHistoricalData('XBT', 'year');
  assert.equal(requests, 2);
  pending.get(365)(response({ XBT: [[1, 12], [2, 13]] }));
  assert.deepEqual((await year).XBT, [[1, 12], [2, 13]]);
  pending.get(180)(response({ XBT: [[1, 78], [2, 79]] }));
  assert.deepEqual(await first, await duplicate);
});

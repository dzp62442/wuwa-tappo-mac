import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
const dir = new URL('../dist/Wuwa Tappo.app/Contents/Resources/original/assets/', import.meta.url);
const entry = readFileSync(new URL('index-BgjmWemv.js', dir), 'utf8');
const desktop = readFileSync(new URL('index-D6nMp6kH.js', dir), 'utf8');
function section(source, start, end) {
  const a = source.indexOf(start), b = source.indexOf(end, a + start.length);
  assert(a >= 0 && b > a, `Missing 1.0.7 behavior: ${start}`);
  return source.slice(a, b);
}
test('official settings migrate disabled random emotes and clamp the probability to 0–50 percent', () => {
  let stored;
  const code = 'const PET_SCALE_DEFAULT=100,PET_SCALE_MIN=30,PET_SCALE_MAX=200;'
    + 'const '+section(entry, 'RANDOM_EMOTE_PROBABILITY_MAX=', 'function applyWindowOpacity(')
    + ';({loadDesktopCatSettings,normalizeRandomEmoteProbability})';
  const api = vm.runInNewContext(code, { DESKTOP_CAT_SETTINGS_STORAGE_KEY: 'fixture',
    localStorage: { getItem: () => stored } });
  assert.equal(api.loadDesktopCatSettings().randomEmoteProbability, 5);
  stored = JSON.stringify({ randomEmoteOnInput: false });
  assert.equal(api.loadDesktopCatSettings().randomEmoteProbability, 0);
  stored = JSON.stringify({ randomCharacter: true, randomAccessory: true, randomEmoteProbability: 70 });
  assert.equal(api.loadDesktopCatSettings().randomEmoteProbability, 50);
  assert.equal(api.loadDesktopCatSettings().randomCharacter, true);
  for (const [input, expected] of [[-10, 0], [3.6, 4], [51, 50], [NaN, 5]]) {
    assert.equal(api.normalizeRandomEmoteProbability(input), expected);
  }
});
test('updating a preset preserves the official PUT contract and custom error message', async () => {
  let actual;
  const update = vm.runInNewContext(section(entry, 'function updatePreset(', 'function deletePreset(') + ';updatePreset', {
    jsonpClient: { put: (...args) => { actual = args; } },
  });
  const body = { preset_id: 417, character_asset_id: 3133, accessory_asset_id: 9, emote_asset_ids: [3178] };
  await update(body, 'Update failed');
  assert.equal(actual[0], 'api/frontend/presets');
  assert.deepEqual({ ...actual[1] }, body);
  assert.equal(actual[2].errorToastMessage, 'Update failed');
});
test('an authentication error from the replaced session cannot log out the new session', () => {
  let handled = 0, toasted = 0;
  const run = vm.runInNewContext(section(entry, 'function processResponseError(', 'function generateUUID(') + ';processResponseError', {
    AxiosHeaders: { from: headers => ({ get: key => headers[key] }) }, getCookie: () => 'new-token',
    handleApiCode: () => { handled++; }, showApiErrorToast: () => { toasted++; },
  });
  for (const code of [10002, 10003]) {
    const stale = { code }; run(stale, { headers: { Authorization: 'Bearer old-token' } });
    assert.equal(stale.staleSession, true);
    assert.equal(handled, 0); assert.equal(toasted, 0);
  }
  run({ code: 10002 }, { headers: { Authorization: 'Bearer new-token' } });
  assert.equal(handled, 1); assert.equal(toasted, 1);
});
test('random outfit keeps one deadline, catches up after sleep, and cancels on disable or unmount', () => {
  let now = 1000, next = 0, changed = 0;
  const timers = new Map(), storage = new Map();
  const api = vm.runInNewContext('let Va,Ga=0,Eo={},cs=false;const lo=1800000,Xl="deadline";'
    + section(desktop, 'function Vs(){', 'function Uu(')
    + ';({configure:Ys,dispose:()=>{cs=true;Vs()},generation:()=>Ga})', {
    me: {value:false}, St: () => false, Pe: () => {}, Date: { now: () => now }, localStorage: { getItem: key => storage.get(key), setItem: (k,v) => storage.set(k,v), removeItem: k => storage.delete(k) },
    setTimeout: (fn, delay) => { const id = ++next; timers.set(id, { fn, delay }); return id; },
    clearTimeout: id => timers.delete(id), zm: () => { changed++; },
  });
  api.configure({ randomCharacter: true, randomAccessory: false });
  for (let n=0; n<100; n++) api.configure({ randomCharacter: true, randomAccessory: true });
  assert.equal(timers.size, 1);
  assert.equal([...timers.values()][0].delay, 1800000);
  now += 1800000 * 4 + 100;
  const [id, timer] = [...timers][0]; timers.delete(id); timer.fn();
  assert.equal(changed, 1); assert.equal(timers.size, 1);
  assert.equal(Number(storage.get('deadline')), 9001000);
  api.configure({ randomCharacter: false, randomAccessory: false });
  assert.equal(timers.size, 0); assert.equal(storage.size, 0);
  api.configure({ randomCharacter: true }); api.dispose(); api.configure({ randomCharacter: true });
  assert.equal(timers.size, 0);
});
test('input random emotes respect zero probability, visibility and the equipped list', () => {
  const probability = { value: 5 }, visible = { value: true }, equipped = { value: [{ id: 3, name: 'happy.png' }] };
  const sent = []; let random = 0;
  const run = vm.runInNewContext(section(desktop, 'function Oa(){', 'function nm(') + ';Oa', {
    me: {value:false}, Qr: () => false, _e: probability, Ce: visible, Ya: equipped, Math: { random: () => random, floor: Math.floor },
    z: path => path, Mu: (emote, reason) => sent.push([emote.id, emote.src, reason]),
  });
  run(); assert.deepEqual(sent, [[3, 'emote/happy.png', 'input']]);
  probability.value = 0; run(); probability.value = 5; visible.value = false; run();
  visible.value = true; random = .05; run(); equipped.value = []; random = 0; run();
  assert.equal(sent.length, 1);
});

test('filter ordering uses the official remote response and the archived order on network failure', async () => {
  let fail = false, localReads = 0;
  const window = { __MACOS_ONLINE__: true };
  const run = vm.runInNewContext(section(entry, 'function isFilterIdList(', 'async function fetchLanguageDictionary(') + ';fetchFilterOrder', {
    window, FILTER_ORDER_PATH: '/app/filter/filter-order.json', normalizeAssetsHost: value => value,
    fetchDiagnosticJson: async () => { if (fail) throw Error('Offline'); return { series: ['1002','1001'], role: ['1512','1312'] }; },
    fetch: async url => { assert.equal(url, 'wuwa://app/public/app/filter/filter-order.json'); localReads++; return { json: async () => ({ series: ['1001'], role: ['1312'] }) }; },
  });
  assert.deepEqual(Array.from((await run('https://official')).role), ['1512','1312']);
  assert.equal(localReads, 0);
  fail = true;
  assert.deepEqual(Array.from((await run('https://official')).role), ['1312']);
  assert.equal(localReads, 1);
  window.__MACOS_ONLINE__ = false;
  await assert.rejects(run('wuwa://app/public'), /Offline/);
});

test('sleep freezes clap input, uses head2 and resets the animated body', () => {
  const me = { value: false }, R = { value: 3 }, I = { value: 1 };
  let clicks = 0;
  const api = vm.runInNewContext(section(desktop, 'function xt(){me.value||', ',rr=pe(')
    + ';' + section(desktop, 'function tu(){R.value=1', 'function Rh(') + ';({xt,nr,tu})', {
    me, R, I, A: { incrementLocalClickCount: () => clicks++ }, pe: get => ({ get value() { return get(); } }),
    P: { value: 'fixture' }, un: () => 1, Q: value => value.action, wn: null,
  });
  api.xt(); assert.equal(api.nr.value, 1);
  me.value = true; api.tu(); api.xt();
  assert.equal(R.value, 1); assert.equal(api.nr.value, 2); assert.equal(clicks, 1);
  me.value = false; api.xt(); assert.equal(clicks, 2);
  assert(desktop.includes('e&&(tu(),ko.value=!1),au(e)'));
  assert(desktop.includes('uo(3,n=>Ee("img",{key:n,src:qt(Zy)'));
});

test('device list keeps the server limit and ignores rows with missing IDs', () => {
  const parse = vm.runInNewContext(section(entry, 'function parseLoginDeviceLimit(', 'function openLoginDeviceLimitWindow(')
    + ';parseLoginDeviceLimit', { readText: value => String(value ?? '').trim(), readTimestamp: Number });
  assert.equal(parse({ devices: [] }), undefined);
  const snapshot = parse({ devices: [{ device_id: 'mac', device_name: 'Test Mac' }, {}], limit: 3, active_device_id: 'mac' });
  assert.equal(snapshot.count, 1); assert.equal(snapshot.limit, 3);
  assert.equal(snapshot.activeDeviceId, 'mac'); assert.equal(snapshot.devices[0].name, 'Test Mac');
});

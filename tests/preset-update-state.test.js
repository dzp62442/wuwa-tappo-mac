import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../dist/Wuwa Tappo.app/Contents/Resources/original/assets/index-D6nMp6kH.js', import.meta.url), 'utf8');
const start = source.indexOf('function Un(e,t){return e.character_asset_id===t.character_asset_id');
const end = source.indexOf('async function mt(e){', start);
assert(start >= 0 && end > start, 'Missing shipped preset update state machine');

function fixture() {
  const appearance = { character_asset_id: 12, accessory_asset_id: 0, emote_asset_ids: [1, 2] };
  const list = { value: [{ preset_id: 417, character_asset_id: 12, emotes: [{ asset_id: 1 }] }] };
  const selected = { value: 417 }, saving = { value: false };
  const computed = get => ({ get value() { return get(); } });
  const requests = [], errors = [];
  let generation = 0, reject = false, release;
  let gate = Promise.resolve();
  const context = {
    L: list, X: selected, ee: saving, pe: computed, et: { value: true }, At: { value: 'bag' },
    A: { isLoggedIn: true, userInfo: {} }, xe: { value: false }, Se: computed(() => saving.value),
    $e: () => ({ ...appearance, emote_asset_ids: [...appearance.emote_asset_ids] }),
    Cn: row => (row.emotes ?? []).map(emote => emote.asset_id),
    Ut: (a,b) => a.length === b.length && a.every((value,index) => value === b[index]),
    get je() { return generation; }, lt: null, pn: value => value, Rr: () => '', Zn: () => '',
    Ve: value => value, tt: value => value,
    Jg: async body => { requests.push(body); await gate; if (reject) throw Error('fixture failure'); return true; },
    ze: () => { selected.value = null; }, pt() {}, Ft: async () => {}, ke() {},
    Ht: error => errors.push(error.message), console: { warn() {} },
  };
  const methods = vm.runInNewContext(source.slice(start,end) + ';({save:Qe,allowed:()=>Ae.value})', context);
  return { ...methods, appearance, selected, saving, list, requests, errors,
    reject: value => { reject = value; },
    pause() { gate = new Promise(resolve => { release = resolve; }); },
    resume() { release(); },
    replaceAccount() { generation++; selected.value = null; saving.value = false; list.value = []; },
  };
}

test('successive emote edits update the same preset; an unchanged outfit remains disabled', async () => {
  const state = fixture();
  assert.equal(state.allowed(), true);
  await state.save(417);
  assert.equal(state.selected.value, 417);
  assert.equal(state.saving.value, false);
  assert.equal(state.allowed(), false);
  state.appearance.emote_asset_ids.push(3);
  assert.equal(state.allowed(), true);
  await state.save(417);
  assert.equal(state.selected.value, 417);
  assert.equal(state.allowed(), false);
  state.appearance.emote_asset_ids = [3, 1];
  assert.equal(state.allowed(), true);
  await state.save(417);
  assert.deepEqual(state.requests.map(row => [row.preset_id, [...row.emote_asset_ids]]),
    [[417,[1,2]], [417,[1,2,3]], [417,[3,1]]]);
});

test('a pending save blocks duplicates and a failed save retains selection for retry', async () => {
  const state = fixture();
  state.pause(); state.reject(true);
  const pending = state.save(417);
  assert.equal(state.saving.value, true);
  assert.equal(state.allowed(), false);
  await state.save(417);
  assert.equal(state.requests.length, 1);
  state.resume(); await pending;
  assert.equal(state.selected.value, 417);
  assert.equal(state.saving.value, false);
  assert.equal(state.allowed(), true);
  assert.deepEqual(state.errors, ['fixture failure']);
  state.reject(false); await state.save(417);
  assert.equal(state.requests.length, 2);
  assert.equal(state.allowed(), false);
});

test('finishing an old account request does not restore its selected preset or data', async () => {
  const state = fixture(); state.pause();
  const pending = state.save(417);
  state.replaceAccount(); state.resume(); await pending;
  assert.equal(state.selected.value, null);
  assert.equal(state.list.value.length, 0);
  assert.equal(state.saving.value, false);
});

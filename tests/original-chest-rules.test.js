import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';
import { setImmediate as nextTurn } from 'node:timers/promises';

// Execute the recovered release expressions themselves. Account state is a
// fixture for pure visibility checks; no account service or inventory is used.
const paths = [
  new URL('../recovered/wuwa-tappo-cn-1.0.7/frontend/assets/index-D6nMp6kH.js', import.meta.url),
  new URL('../dist/Wuwa Tappo.app/Contents/Resources/original/assets/index-D6nMp6kH.js', import.meta.url),
];

function section(source, start, end) {
  const first = source.indexOf(start), last = source.indexOf(end, first);
  assert(first >= 0 && last > first, `Original chest source changed: ${start}`);
  return source.slice(first, last);
}

function gate() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

function chestRequests() {
  const source = readFileSync(paths[1], 'utf8'), ref = value => ({ value });
  const animation = gate(), claim = gate(), bagReads = [], claims = [];
  let balance = 3000, session = 'fixture';
  const context = vm.createContext({
    A: { isLoggedIn: true, get totalClickCount() { return balance; }, cumulativeClickCount: 3500,
      applyChestClickConsume(count) { balance -= count; } },
    k: ref(false), fr: ref(false), Vt: ref(false), Ei: ref(false), Oi: ref(false),
    xi: ref(false), Di: ref(false), _r: ref(true), kr: ref(true), O: ref('fixture'),
    E: ref(false), N: ref(false), S: ref([]), T: ref([]), me: ref(false), Kl: 1000, In: 1,
    Oe: () => false, St: () => false, We: () => session, gm: () => animation.promise, Ef() {},
    Yg() { const read = gate(); bagReads.push(read); return read.promise; },
    wg(args) { claims.push(args.place); return claim.promise; },
    Wg: value => value, tt: value => value, ll: () => true, em() {}, Tn() {}, xf() {}, Df() {}, Of() {}, bg() {},
    Ny() {}, ei() {}, oo() {}, pt() {}, ho: () => '', dl: () => false, Mt: s => s, ni: t => t, Ve: s => s,
    sn() {}, oh: 0, sr: ref([]), ia: new Map(), window: { setTimeout() {} }, Hf: 0, $g: 0,
    ge() {}, ke() {}, go(error) { return error?.code; }, Ht() {}, Su() {}, Bf: () => false, Nf() {}, qf() {},
    console: { warn() {} },
  });
  vm.runInContext(section(source, 'let He = null, bagSession = null;', 'let ht=null;async function') +
    section(source, 'function G(){const e=new Map;for(const t of S.value)', 'async function le(e){He&&') +
    section(source, 'async function im(', 'function cm(e){') +
    section(source, 'async function Eu(e){', 'function Sr('), context);
  return { animation, claim, bagReads, claims, context, balance: () => balance,
    hints: () => context.sr.value.map(item => context.sm(item)), replaceSession() { session = 'different'; context.In++; } };
}

test('a slow bag read cannot delay a claim beyond its animation or hold the next chest locked', async () => {
  const s = chestRequests();
  const first = s.context.Eu('left');
  await s.context.Eu('left');
  assert.deepEqual(s.claims, []);
  s.animation.resolve(); await nextTurn();
  assert.deepEqual(s.claims, ['left']);
  await s.context.Eu('right');
  s.claim.resolve({ click_consume: 1000, asset_name: 'item', asset_type: 'emote', asset_id: 42 });
  await first;
  assert.equal(s.context.fr.value, false);
  assert.equal(s.balance(), 2000);
  assert.deepEqual(s.hints(), ['']);
  assert.equal(s.bagReads.length, 1);
  s.bagReads[0].resolve([]); await nextTurn();
  assert.equal(s.bagReads.length, 2);
  s.bagReads[1].resolve([{ asset_id: 42, quantity: 1 }]); await nextTurn();
  assert.equal(s.context.S.value[0].quantity, 1);
  assert.deepEqual(s.claims, ['left']);
});

test('a fast pre-claim read preserves the original reward labels', async () => {
  for (const owned of [false, true]) {
    const s = chestRequests(), opening = s.context.Eu('right');
    s.bagReads[0].resolve(owned ? [{ asset_id: 42, quantity: 1 }] : []);
    await nextTurn();
    assert.deepEqual(s.claims, ['right']);
    s.context.S.value = []; // Later inventory updates must not change this hint.
    s.claim.resolve({ click_consume: 1000, asset_name: 'item', asset_type: 'emote', asset_id: 42 });
    s.animation.resolve(); await opening;
    assert.deepEqual(s.hints(), [owned ? 'reward_item_duplicate' : 'reward_item_new_emote']);
    s.bagReads[1].resolve([]); await nextTurn();
  }
});

test('a replaced session or a failed claim cannot spend clicks or cause a second claim', async () => {
  for (const replaced of [true, false]) {
    const s = chestRequests(), opening = s.context.Eu('left');
    if (replaced) s.replaceSession();
    s.bagReads[0].reject(Error('fixture timeout')); await nextTurn();
    if (!replaced) s.claim.reject(Error('fixture unavailable'));
    s.animation.resolve(); await opening;
    assert.deepEqual(s.claims, replaced ? [] : ['left']);
    assert.equal(s.balance(), 3000);
    assert.equal(s.context.fr.value, false);
  }
});

test('a current account auth rejection from the bag stops the 1.0.7 claim', async () => {
  for (const code of [10002, 10003]) {
    const s = chestRequests(), opening = s.context.Eu('left');
    s.bagReads[0].reject(Object.assign(Error('expired fixture'), { code }));
    await nextTurn();
    s.animation.resolve(); await opening;
    assert.deepEqual(s.claims, []);
    assert.equal(s.balance(), 3000);
    assert.equal(s.context.fr.value, false);
  }
});

test('late inventory and claim responses cannot overwrite a replacement account', async () => {
  const s = chestRequests(), opening = s.context.Eu('left');
  s.animation.resolve(); await nextTurn();
  s.replaceSession();
  const newRead = s.context.Et();
  s.bagReads[1].resolve([{ asset_id: 7, quantity: 2 }]); await newRead;
  s.bagReads[0].resolve([{ asset_id: 42, quantity: 1 }]);
  s.claim.resolve({ click_consume: 1000, asset_name: 'item', asset_type: 'emote', asset_id: 42 });
  await opening;
  assert.equal(s.context.S.value[0].asset_id, 7);
  assert.equal(s.balance(), 3000);
  assert.deepEqual(s.hints(), []);
  assert.equal(s.bagReads.length, 2);
});

function originalRules(source, values = {}) {
  const constants = source.match(/Qo=30\*6e4,Kl=1e3,\$0=2e3,/);
  assert(constants, 'Missing original chest constants');
  const ref = value => ({ value });
  let loginEntries = 0;
  const context = {
    pe: getter => ({ get value() { return getter(); } }),
    A: { isLoggedIn: values.loggedIn ?? true, totalClickCount: values.clicks ?? 0 },
    Vt: ref(values.loading ?? false), fr: ref(false), k: ref(values.disablePointer ?? false),
    Kt: ref(values.leftMs ?? 0), Xt: ref(values.rightMs ?? 0), Dr: ref(0), Fr: ref(0),
    ra: ref(values.clicks ?? 0), ve: ref(values.always ?? false), ue: ref(values.hover ?? false),
    Ei: ref(false), Oi: ref(false), xi: ref(false), Di: ref(false), ii: () => 1_000_000,
    Oe: () => false, Ef: () => {}, Vn: () => { loginEntries++; },
    of: () => { throw Error('Guest chest attempted a reward request'); },
  };
  const code = 'const Qo=30*6e4,Kl=1e3,$0=2e3;'
    + section(source, 'function wu(e){', 'function _u(')
    + section(source, 'const _r=pe(', 'function dm(){')
    + section(source, 'async function Eu(e){', 'function Sr(')
    + `;({snapshot:()=>({left:La.value,right:Ba.value,leftReady:_r.value,rightReady:kr.value,
      actionable:fm(),duration:Qo,minimum:Kl,twoSlots:$0}),
      remaining:Kr,seconds:bu,format:wu,cooldown:xa,open:Eu})`;
  const api = vm.runInNewContext(code, context);
  return { api, context, loginEntries: () => loginEntries };
}

for (const path of paths) {
  const source = readFileSync(path, 'utf8');
  const label = path.pathname.includes('/recovered/') ? 'official recovery' : 'shipped macOS bundle';
  test(`${label}: guest always has two login entries regardless of clicks`, async () => {
    for (const clicks of [0, 999, 1000, 1999, 2000]) {
      const { api, context, loginEntries } = originalRules(source, { loggedIn: false, clicks });
      assert.equal(api.snapshot().left, true);
      assert.equal(api.snapshot().right, true);
      await api.open('left');
      await api.open('right');
      assert.equal(loginEntries(), 2);
      assert.equal(context.A.totalClickCount, clicks);
      assert.equal(context.Dr.value, 0);
      assert.equal(context.Fr.value, 0);
    }
  });
  test(`${label}: logged-in visibility follows character balance and cooldowns`, () => {
    const cases = [
      [{ clicks: 999, always: true, hover: true }, [false, false]],
      [{ clicks: 1000 }, [true, false]],
      [{ clicks: 1999 }, [true, false]],
      [{ clicks: 1000, leftMs: 1000 }, [false, true]],
      [{ clicks: 1000, leftMs: 1000, rightMs: 1000 }, [false, false]],
      [{ clicks: 1000, leftMs: 1000, rightMs: 1000, hover: true }, [false, true]],
      [{ clicks: 2000 }, [true, true]],
      [{ clicks: 2000, leftMs: 1000 }, [false, true]],
      [{ clicks: 2000, leftMs: 1000, rightMs: 1000 }, [false, false]],
      [{ clicks: 2000, leftMs: 1000, rightMs: 1000, hover: true }, [true, true]],
      [{ clicks: 2000, leftMs: 1000, rightMs: 1000, always: true }, [true, true]],
    ];
    for (const [values, expected] of cases) {
      const state = originalRules(source, values).api.snapshot();
      assert.deepEqual([state.left, state.right], expected, JSON.stringify(values));
      assert.equal(state.actionable, (state.left && state.leftReady) || (state.right && state.rightReady));
    }
  });
  test(`${label}: thirty-minute per-slot cooldown and deadline boundaries`, () => {
    const { api, context } = originalRules(source);
    assert.equal(api.snapshot().duration, 1_800_000);
    assert.equal(api.snapshot().minimum, 1000);
    assert.equal(api.snapshot().twoSlots, 2000);
    api.cooldown('left', 1_800_000);
    assert.equal(context.Dr.value, 1_800_000);
    assert.equal(context.Kt.value, 0);
    assert.equal(context.Xt.value, 0);
    assert.equal(context.Fr.value, 0);
    assert.equal(api.remaining(1_000_001), 1);
    assert.equal(api.remaining(1_000_000), 0);
    assert.equal(api.remaining(999_999), 0);
    for (const invalid of [undefined, null, -1, NaN, Infinity]) assert.equal(api.remaining(invalid), 0);
    assert.equal(api.format(api.seconds(1_800_000)), '30:00');
    assert.equal(api.format(api.seconds(1)), '00:01');
  });
}

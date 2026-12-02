import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';
import { setImmediate as nextTurn } from 'node:timers/promises';

// Execute the recovered release expressions themselves. Account state is a
// fixture for pure visibility checks; no account service or inventory is used.
const paths = [
  new URL('../recovered/wuwa-tappo-cn-1.0.6/frontend/assets/index-BIjyJvO4.js', import.meta.url),
  new URL('../dist/Wuwa Tappo.app/Contents/Resources/original/assets/index-BIjyJvO4.js', import.meta.url),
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
    S: { isLoggedIn: true, get totalClickCount() { return balance; }, cumulativeClickCount: 3500,
      applyChestClickConsume(count) { balance -= count; } },
    Je: ref(false), Qn: ref(false), Dt: ref(false), si: ref(false), ci: ref(false),
    li: ref(false), ui: ref(false), co: ref(true), uo: ref(true), B: ref('fixture'),
    E: ref(false), N: ref(false), C: ref([]), T: ref([]), wl: 1000,
    Le: () => false, cn: () => session, Dh: () => animation.promise, ef() {},
    Zv() { const read = gate(); bagReads.push(read); return read.promise; },
    Ov(args) { claims.push(args.place); return claim.promise; },
    Qv: value => value, ct: value => value, Fs: () => true, wh() {}, Un() {}, tf() {}, of() {}, nf() {}, Fv() {},
    Wg() {}, La() {}, af: () => false, Ns: () => false, St: s => s, Ba: t => t, Oe: s => s,
    _n() {}, Ap: 0, $n: ref([]), Vr: new Map(), window: { setTimeout() {} }, cf: 0, ag: 0,
    ge() {}, Go() {}, qr(error) { return error?.code; }, Nt() {}, console: { warn() {} },
  });
  vm.runInContext(section(source, 'let He = null, bagSession = null;', 'let ut=null;async function') +
    section(source, 'function G(){const e=new Map;for(const t of C.value)', 'async function re(e){He&&') +
    section(source, 'async function Ah(', 'function Mh(e){') +
    section(source, 'async function nu(e){', 'function fo('), context);
  return { animation, claim, bagReads, claims, context, balance: () => balance,
    hints: () => context.$n.value.map(item => context.Rh(item)), replaceSession() { session = 'different'; } };
}

test('a slow bag read cannot delay a claim beyond its animation or hold the next chest locked', async () => {
  const s = chestRequests();
  const first = s.context.nu('left');
  await s.context.nu('left');
  assert.deepEqual(s.claims, []);
  s.animation.resolve(); await nextTurn();
  assert.deepEqual(s.claims, ['left']);
  await s.context.nu('right');
  s.claim.resolve({ click_consume: 1000, asset_name: 'item', asset_type: 'emote', asset_id: 42 });
  await first;
  assert.equal(s.context.Qn.value, false);
  assert.equal(s.balance(), 2000);
  assert.deepEqual(s.hints(), ['']);
  assert.equal(s.bagReads.length, 1);
  s.bagReads[0].resolve([]); await nextTurn();
  assert.equal(s.bagReads.length, 2);
  s.bagReads[1].resolve([{ asset_id: 42, quantity: 1 }]); await nextTurn();
  assert.equal(s.context.C.value[0].quantity, 1);
  assert.deepEqual(s.claims, ['left']);
});

test('a fast pre-claim read preserves the original reward labels', async () => {
  for (const owned of [false, true]) {
    const s = chestRequests(), opening = s.context.nu('right');
    s.bagReads[0].resolve(owned ? [{ asset_id: 42, quantity: 1 }] : []);
    await nextTurn();
    assert.deepEqual(s.claims, ['right']);
    s.context.C.value = []; // Later inventory updates must not change this hint.
    s.claim.resolve({ click_consume: 1000, asset_name: 'item', asset_type: 'emote', asset_id: 42 });
    s.animation.resolve(); await opening;
    assert.deepEqual(s.hints(), [owned ? 'reward_item_duplicate' : 'reward_item_new_emote']);
    s.bagReads[1].resolve([]); await nextTurn();
  }
});

test('a replaced session or a failed claim cannot spend clicks or cause a second claim', async () => {
  for (const replaced of [true, false]) {
    const s = chestRequests(), opening = s.context.nu('left');
    if (replaced) s.replaceSession();
    s.bagReads[0].reject(Error('fixture timeout')); await nextTurn();
    if (!replaced) s.claim.reject(Error('fixture unavailable'));
    s.animation.resolve(); await opening;
    assert.deepEqual(s.claims, replaced ? [] : ['left']);
    assert.equal(s.balance(), 3000);
    assert.equal(s.context.Qn.value, false);
  }
});

test('a current account auth rejection from the bag stops the 1.0.6 claim', async () => {
  for (const code of [10002, 10003]) {
    const s = chestRequests(), opening = s.context.nu('left');
    s.bagReads[0].reject(Object.assign(Error('expired fixture'), { code }));
    await nextTurn();
    s.animation.resolve(); await opening;
    assert.deepEqual(s.claims, []);
    assert.equal(s.balance(), 3000);
    assert.equal(s.context.Qn.value, false);
  }
});

test('late inventory and claim responses cannot overwrite a replacement account', async () => {
  const s = chestRequests(), opening = s.context.nu('left');
  s.animation.resolve(); await nextTurn();
  s.replaceSession();
  const newRead = s.context.Rt();
  s.bagReads[1].resolve([{ asset_id: 7, quantity: 2 }]); await newRead;
  s.bagReads[0].resolve([{ asset_id: 42, quantity: 1 }]);
  s.claim.resolve({ click_consume: 1000, asset_name: 'item', asset_type: 'emote', asset_id: 42 });
  await opening;
  assert.equal(s.context.C.value[0].asset_id, 7);
  assert.equal(s.balance(), 3000);
  assert.deepEqual(s.hints(), []);
  assert.equal(s.bagReads.length, 2);
});

function originalRules(source, values = {}) {
  const constants = source.match(/Or=30\*6e4,wl=1e3,o0=2e3,/);
  assert(constants, 'Missing original chest constants');
  const ref = value => ({ value });
  let loginEntries = 0;
  const context = {
    pe: getter => ({ get value() { return getter(); } }),
    S: { isLoggedIn: values.loggedIn ?? true, totalClickCount: values.clicks ?? 0 },
    Dt: ref(values.loading ?? false), Qn: ref(false), Je: ref(values.disablePointer ?? false),
    Qt: ref(values.leftMs ?? 0), Zt: ref(values.rightMs ?? 0), or: ref(0), rr: ref(0),
    Re: ref(values.clicks ?? 0), Ur: ref(values.always ?? false), D: ref(values.hover ?? false),
    si: ref(false), ci: ref(false), li: ref(false), ui: ref(false), Us: () => 1_000_000,
    Le: () => false, ef: () => {}, nt: () => { loginEntries++; },
    of: () => { throw Error('Guest chest attempted a reward request'); },
  };
  const code = 'const Or=30*6e4,wl=1e3,o0=2e3;'
    + section(source, 'function Kc(e){', 'function lo(){')
    + section(source, 'const co=pe(', 'function Eh(){')
    + section(source, 'async function nu(e){', 'function fo(')
    + `;({snapshot:()=>({left:ba.value,right:_a.value,leftReady:co.value,rightReady:uo.value,
      actionable:Th(),duration:Or,minimum:wl,twoSlots:o0}),
      remaining:Fo,seconds:Xc,format:Kc,cooldown:va,open:nu})`;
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
      assert.equal(context.S.totalClickCount, clicks);
      assert.equal(context.or.value, 0);
      assert.equal(context.rr.value, 0);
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
    assert.equal(context.or.value, 1_800_000);
    assert.equal(context.Qt.value, 0);
    assert.equal(context.Zt.value, 0);
    assert.equal(context.rr.value, 0);
    assert.equal(api.remaining(1_000_001), 1);
    assert.equal(api.remaining(1_000_000), 0);
    assert.equal(api.remaining(999_999), 0);
    for (const invalid of [undefined, null, -1, NaN, Infinity]) assert.equal(api.remaining(invalid), 0);
    assert.equal(api.format(api.seconds(1_800_000)), '30:00');
    assert.equal(api.format(api.seconds(1)), '00:01');
  });
}

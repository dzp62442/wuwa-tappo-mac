import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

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

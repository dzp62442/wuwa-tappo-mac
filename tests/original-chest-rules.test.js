import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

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

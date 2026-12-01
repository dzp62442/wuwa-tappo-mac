import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../original-adapter/session.js', import.meta.url), 'utf8');
function client(postMessage, initial = {}) {
  const window = { __MACOS_INITIAL_SESSION__: initial, webkit: { messageHandlers: { originalSession: { postMessage } } } };
  vm.runInNewContext(source, { window, Date, Set, Number, String, Error, Promise });
  return window.__MACOS_SESSION__;
}

test('session values update synchronously and persist in order before IPC events', async () => {
  const calls = [];
  let release;
  const first = new Promise(resolve => { release = resolve; });
  const session = client(async payload => { calls.push(payload); if (calls.length === 1) await first; });
  session.set('infoToken', 'test-token', 7);
  session.set('lastLoginTime', '123', 7);
  assert.equal(session.get('infoToken'), 'test-token');
  await Promise.resolve();
  assert.equal(calls.length, 1);
  release(); await session.flush();
  assert.deepEqual(calls.map(c => c.name), ['infoToken', 'lastLoginTime']);
  session.set('infoToken', '', -1); await session.flush();
  assert.equal(session.get('infoToken'), null);
});

test('session expiry, native cross-window snapshots and persistence failures', async () => {
  const session = client(async () => { throw Error('Keychain unavailable'); }, { infoToken: { value: 'expired', expires: 1 } });
  assert.equal(session.get('infoToken'), null);
  session.receive({ infoToken: { value: 'other-window', expires: Date.now() + 10000 } });
  assert.equal(session.get('infoToken'), 'other-window');
  session.set('infoToken', 'new', 7);
  await assert.rejects(session.flush(), /could not be saved/);
  assert.throws(() => session.set('unsupported', 'value', 7), /Unsupported/);
});

test('official Date expiry is persisted exactly even when earlier session writes are still pending', async () => {
  const calls = []; let release;
  const gate = new Promise(resolve => { release = resolve; });
  const session = client(async payload => { calls.push(payload); if (calls.length === 1) await gate; });
  session.set('lang', 'zh', 7);
  const expires = new Date(Date.now() + 3600000);
  session.set('infoToken', 'renewed-token', expires);
  session.set('lastLoginTime', String(expires.getTime()), expires);
  assert.equal(session.get('infoToken'), 'renewed-token');
  release(); await session.flush();
  for (const payload of calls.slice(1)) {
    assert.equal(payload.expiresAt, expires.getTime());
    assert(payload.days > 0 && payload.days < 1);
  }
  session.set('infoToken', 'expired', new Date(1));
  assert.equal(session.get('infoToken'), null);
  assert.throws(() => session.set('infoToken', 'invalid', new Date(NaN)), /Invalid session expiry/);
});

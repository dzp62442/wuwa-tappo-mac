import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../original-adapter/tauri.js', import.meta.url), 'utf8');
function fixture() {
  const handlers = new Map();
  const window = { addEventListener: (name, fn) => handlers.set(name, fn), fetch: async () => {},
    webkit: { messageHandlers: { originalLog: { postMessage() {} } } } };
  vm.runInNewContext(source, { window, URL, location: { href: 'wuwa://app/index.html?window=main' },
    console: { warn() {}, error() {} } });
  return { window, handlers, ipc: window.__TAURI_INTERNALS__, diagnostics: window.__ORIGINAL_DIAGNOSTICS__ };
}
test('repeated official listen/unlisten releases the captured callback as well as its listener', async () => {
  const { window, ipc, diagnostics } = fixture();
  let calls = 0;
  for (let n = 0; n < 2000; n++) {
    const handler = ipc.transformCallback(() => { calls++; });
    const id = await ipc.invoke('plugin:event|listen', { event: 'fixture', handler });
    window.__ORIGINAL_RECEIVE__('fixture', {});
    window.__TAURI_EVENT_PLUGIN_INTERNALS__.unregisterListener('fixture', id);
    await ipc.invoke('plugin:event|unlisten', { eventId: id });
    window.__ORIGINAL_RECEIVE__('fixture', {});
    assert.equal(diagnostics.lifecycle.callbacks, 0);
    assert.equal(diagnostics.lifecycle.listeners, 0);
  }
  assert.equal(calls, 2000);
});
test('unlisten IPC alone and one-shot callbacks also release their entries', async () => {
  const { window, ipc, diagnostics } = fixture();
  const handler = ipc.transformCallback(() => {}, true);
  const id = await ipc.invoke('plugin:event|listen', { event: 'fixture', handler });
  window.__ORIGINAL_RECEIVE__('fixture', {});
  assert.equal(diagnostics.lifecycle.callbacks, 0);
  await ipc.invoke('plugin:event|unlisten', { eventId: id });
  assert.equal(diagnostics.lifecycle.listeners, 0);
});
test('repeated resource failures retain a bounded diagnostic history', () => {
  const { handlers, diagnostics } = fixture();
  for (let n = 0; n < 1000; n++) handlers.get('error')({ message: `${n}:` + 'x'.repeat(3000) });
  assert.equal(diagnostics.errors.length, 200);
  assert(diagnostics.errors[0].startsWith('800:'));
  assert(diagnostics.errors.every(message => message.length <= 1500));
});

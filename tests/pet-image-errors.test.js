import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../original-adapter/tauri.js', import.meta.url), 'utf8');

function adapter() {
  const events = new Map(), reports = [];
  const window = {
    fetch: async () => {},
    webkit: { messageHandlers: { originalLog: { postMessage: message => reports.push(message) } } },
    addEventListener(name, handler, capture) {
      if (name === 'error' || name === 'load') assert.equal(capture, true);
      events.set(name, handler);
    },
  };
  vm.runInNewContext(source, { window, URL, location: { href: 'wuwa://app/index.html?window=main' },
    console: { warn() {}, error() {} } });
  return { events, reports, diagnostics: window.__ORIGINAL_DIAGNOSTICS__ };
}

test('failed pet layers hide the WebKit broken-image frame and recover after a successful load', () => {
  for (const layer of ['cat-stack', 'cat-friend--stack']) {
    const { events, reports, diagnostics } = adapter();
    const image = {
      src: 'wuwa://app/library/assets/配件/素材图/accessory_1089.png',
      matches: selector => selector.includes(`.${layer} > img.cat`),
      style: { removeProperty(key) { delete this[key]; } },
    };
    events.get('error')({ target: image });
    assert.equal(image.style.visibility, 'hidden');
    assert.equal(diagnostics.errors[0], `Resource: ${image.src}`);
    assert.equal(reports[0].kind, 'error');
    events.get('load')({ target: image });
    assert.equal(image.style.visibility, undefined);
  }
});

test('other images and script errors retain their display and diagnostic behavior', () => {
  const { events, diagnostics } = adapter();
  const other = { src: 'wuwa://app/menu.png', matches: () => false, style: {} };
  events.get('error')({ target: other });
  events.get('load')({ target: other });
  events.get('error')({ message: 'fixture script error' });
  assert.deepEqual(other.style, {});
  assert.deepEqual(Array.from(diagnostics.errors), ['Resource: wuwa://app/menu.png', 'fixture script error']);
});

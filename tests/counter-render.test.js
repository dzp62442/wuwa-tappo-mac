import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

// Exercise the expression actually present in the staged original frontend.
const source = readFileSync(new URL('../dist/Wuwa Tappo.app/Contents/Resources/original/assets/index-D6nMp6kH.js', import.meta.url), 'utf8');
const start = source.indexOf('Ee("div",X0,[(Re(!0),qe(co,null,uo(Array.from(yi(eh.value))');
const end = source.indexOf(',128))])', start);
assert(start >= 0 && end > start, 'Desktop counter glyph patch is missing');
const expression = source.slice(start, end + ',128))])'.length);
const render = vm.runInNewContext(`value => { const eh={value}; return ${expression}; }`, {
  Ee: (tag, props, children) => ({ tag, props, children }),
  qe: (tag, props, children) => ({ tag, props, children }),
  Re: () => undefined,
  uo: (items, fn) => Array.from(items, fn),
  yi: value => value == null ? '' : String(value),
  co: 'fragment', X0: { class: 'text web-bold-font' },
});

test('desktop counter retains the exact value using one inline glyph per character', () => {
  for (const value of [0, 8, 1000001, '9000000+', '１２３', '1😀2']) {
    const node = render(value);
    const glyphs = node.children[0].children;
    assert.equal(glyphs.map(glyph => glyph.children).join(''), String(value));
    assert.equal(glyphs.length, Array.from(String(value)).length);
    glyphs.forEach((glyph, index) => {
      assert.equal(glyph.tag, 'span');
      assert.equal(glyph.props.key, index);
      assert.equal(glyph.props.style, 'display:inline-block');
    });
  }
});

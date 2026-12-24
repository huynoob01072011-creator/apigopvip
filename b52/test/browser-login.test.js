import test from 'node:test';
import assert from 'node:assert/strict';
import { browserLogin, b52LoginUrl } from '../src/browser-login.js';

test('browserLogin refuses to start Chromium without credentials', async () => {
  await assert.rejects(() => browserLogin({ username: '', password: '' }), /B52_USERNAME/);
});

test('browserLogin defaults to the B52 lobby URL and honours B52_URL', async () => {
  const saved = process.env.B52_URL;
  try {
    delete process.env.B52_URL;
    assert.equal(b52LoginUrl(), 'https://play.b52.promo/?app_id=B52');
    process.env.B52_URL = 'https://play.b52.example.com/';
    assert.equal(b52LoginUrl(), 'https://play.b52.example.com/?app_id=B52');
  } finally {
    if (saved === undefined) delete process.env.B52_URL; else process.env.B52_URL = saved;
  }
});

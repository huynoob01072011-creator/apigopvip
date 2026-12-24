import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Session, normalizeAuth, loginRequest } from '../src/session.js';

test('HTTP login stores the B52 token and refreshes only when it is close to expiry', async t => {
  const directory = await mkdtemp(join(tmpdir(), 'b52-session-'));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const file = join(directory, 'session.json');
  let calls = 0;
  const request = async ({ username, password }) => {
    calls++;
    assert.equal(username, 'demo');
    assert.equal(password, 'secret');
    return { token: 'token-1', username, expiresAt: Date.now() + 60 * 60 * 1000 };
  };
  const session = new Session(null, { file, username: 'demo', password: 'secret', request });
  await session.refresh({ force: true });
  assert.equal(session.token, 'token-1');
  assert.equal(calls, 1);
  const saved = JSON.parse(await readFile(file, 'utf8'));
  assert.equal(saved.token, 'token-1');
  await session.refresh();
  assert.equal(calls, 1);
  const reloaded = await Session.load(file, { username: 'demo', password: 'secret', request });
  assert.equal(reloaded.token, 'token-1');
  assert.equal(reloaded.wsToken, 'token-1');
});

test('Missing credentials fail with the login command instead of a network call', async () => {
  const session = new Session(null, { file: null });
  await assert.rejects(() => session.refresh({ force: true }), /Run npm run login/);
});

test('normalizeAuth maps the login.aspx item and hides nothing needed by the clients', () => {
  const auth = normalizeAuth({ token: 't', session_id: 's', id: 1, username: 'u', fullname: 'User', avatar: 'a' });
  assert.equal(auth.token, 't');
  assert.equal(auth.sessionId, 's');
  assert.equal(auth.username, 'u');
  assert.equal(auth.displayName, 'User');
  assert.ok(auth.expiresAt > Date.now());
});

test('loginRequest reads data[0].token from the login.aspx response', async () => {
  const auth = await loginRequest({
    username: 'u', password: 'p',
    request: async (url, options) => {
      assert.match(url, /\/user\/login\.aspx$/);
      assert.equal(options.method, 'POST');
      assert.equal(options.body.username, 'u');
      return { data: [{ token: 'login-token', username: 'u' }] };
    },
  });
  assert.equal(auth.token, 'login-token');
});

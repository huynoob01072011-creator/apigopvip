import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { readdir, mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Store } from '../src/store.js';
import { games } from '../src/games.js';

const execute = promisify(execFile);
const root = fileURLToPath(new URL('../', import.meta.url));

test('Each dedicated file selects one distinct game even from another directory with all games configured', async () => {
  const files = (await readdir(root)).filter(file => file.endsWith('api.js'));
  assert.equal(files.length, games.length);
  const keys = [];
  for (const file of files) {
    const { stdout, stderr } = await execute(process.execPath, [join(root, file), 'games'], {
      cwd: tmpdir(), env: { ...process.env, B52_GAMES: 'all' }, timeout: 10000,
    });
    const selected = JSON.parse(stdout);
    assert.equal(stderr, '');
    assert.equal(selected.length, 1, file);
    keys.push(selected[0].key);
    if (file === 'taixiuapi.js') assert.equal(selected[0].key, 'tai-xiu');
  }
  assert.deepEqual(keys.sort(), games.map(game => game.key).sort());
});

test('A dedicated file rejects selecting a different game before starting network clients', async () => {
  await assert.rejects(execute(process.execPath, [join(root, 'taixiuapi.js'), '--games', 'aviator']), error => {
    assert.equal(error.code, 1);
    assert.equal(error.stdout, '');
    assert.match(error.stderr, /only reads tai-xiu/);
    return true;
  });
});

test('Live console events retain game data and hide credentials before output', async t => {
  const directory = await mkdtemp(join(tmpdir(), 'b52-output-'));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const game = games.find(game => game.key === 'tai-xiu');
  const lines = [];
  const store = new Store({ directory, onEvent: event => lines.push(JSON.stringify(event)) });
  await store.init([game]);
  store.ingest(game, [1, true, 0]);
  store.ingest(game, [5, { cmd: 1004, sid: 42, d1: 4, d2: 5, d3: 6, accessToken: 'private-token' }]);
  await store.flush();
  assert.equal(lines.length, 1);
  assert(!lines.join('').includes('private-token'));
  const result = JSON.parse(lines[0]);
  assert.equal(result.game, 'tai-xiu');
  assert.equal(result.sessionId, 42);
  assert.equal(result.kind, 'result');
  assert.equal(result.result.total, 15);
  assert.equal(result.result.taiXiu, 'tai');
});

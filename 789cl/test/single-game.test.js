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
      cwd: tmpdir(), env: { ...process.env, C789_GAMES: 'all' }, timeout: 10000,
    });
    const selected = JSON.parse(stdout);
    assert.equal(stderr, '');
    assert.equal(selected.length, 1, file);
    keys.push(selected[0].key);
    if (file === 'sunphungapi.js') assert.equal(selected[0].key, 'sun-phung');
  }
  assert.deepEqual(keys.sort(), games.map(game => game.key).sort());
});

test('A dedicated file rejects selecting a different game before starting network clients', async () => {
  await assert.rejects(execute(process.execPath, [join(root, 'sunphungapi.js'), '--games', 'volta']), error => {
    assert.equal(error.code, 1);
    assert.equal(error.stdout, '');
    assert.match(error.stderr, /only reads sun-phung/);
    return true;
  });
});

test('Live console events retain game data and hide credentials before output', async t => {
  const directory = await mkdtemp(join(tmpdir(), 'c789-output-'));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const game = games.find(game => game.key === 'xoc-dia-tu-linh');
  const lines = [];
  const store = new Store({ directory, onEvent: event => lines.push(JSON.stringify(event)) });
  await store.init([game]);
  store.ingest(game, [1, true, 0]);
  store.ingest(game, [5, { cmd: 202, sid: 42, gr: [{ dice: [1, 2, 3] }], token: 'private-token' }]);
  store.ingest(game, [5, { cmd: 907, dice: { d1: 5, d2: 5, d3: 1 } }]);
  await store.flush();
  assert.equal(lines.length, 2);
  assert(!lines.join('').includes('private-token'));
  const snapshot = JSON.parse(lines[0]);
  const result = JSON.parse(lines[1]);
  assert.equal(snapshot.source, 'wss');
  assert.deepEqual(snapshot.payload.gr[0].dice, [1, 2, 3]);
  assert.equal(result.game, 'xoc-dia-tu-linh');
  assert.equal(result.sessionId, 42);
  assert.equal(result.kind, 'result');
  assert.equal(result.payload.dice.d1, 5);
});

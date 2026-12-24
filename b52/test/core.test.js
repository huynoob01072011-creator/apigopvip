import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { decodeFrame, GameSocket } from '../src/ws-client.js';
import { normalize, resultSummary } from '../src/normalize.js';
import { Store } from '../src/store.js';
import { games, selectGames } from '../src/games.js';
import { b52Origin, b52ApiOrigin, normalizeB52Url } from '../src/b52-url.js';
import { redact } from '../src/redact.js';
import { createApi } from '../src/server.js';

const byKey = key => games.find(game => game.key === key);
const summary = (key, payload) => normalize(byKey(key), [5, payload]).result;

test('B52_URL and B52_API_ORIGIN drive every origin so a domain change needs no code edit', () => {
  const keys = ['B52_URL', 'B52_API_ORIGIN', 'B52_LOGIN_ORIGIN'];
  const saved = Object.fromEntries(keys.map(key => [key, process.env[key]]));
  try {
    for (const key of keys) delete process.env[key];
    assert.equal(b52Origin(), 'https://play.b52.promo');
    assert.equal(b52ApiOrigin(), 'https://api.wsmt8g.cc');
    process.env.B52_URL = 'play.b52.example.com/';
    assert.equal(normalizeB52Url('HTTPS://Play.B52.Example.com:443/some/path?x=1'), 'https://play.b52.example.com');
    assert.equal(b52Origin(), 'https://play.b52.example.com');
    process.env.B52_API_ORIGIN = 'https://api.b52.example.net/';
    assert.equal(b52ApiOrigin(), 'https://api.b52.example.net');
    assert.throws(() => normalizeB52Url('https://'), /Invalid B52_URL/);
  } finally {
    for (const key of keys) { if (saved[key] === undefined) delete process.env[key]; else process.env[key] = saved[key]; }
  }
});

test('JSON frames keep real integer result fields and malformed MessagePack fails loudly', () => {
  const frame = [5, { cmd: 1004, d1: 6, d2: 6, d3: 1, gBB: 905055499 }];
  assert.deepEqual(decodeFrame(Buffer.from(JSON.stringify(frame)), false), frame);
  assert.throws(() => decodeFrame(Buffer.from([0xc1]), true));
});

test('Credentials are redacted from frames, URLs and headers', () => {
  const safe = JSON.stringify(redact({
    frame: [1, 'MiniGame', '', '', { accessToken: 'access-secret', token: 'token-secret' }],
    url: 'wss://example.test/ws?token=query-secret&tableId=314',
    authorization: 'auth-secret',
  }));
  for (const secret of ['access-secret', 'token-secret', 'query-secret', 'auth-secret']) assert(!safe.includes(secret));
  assert(safe.includes('tableId=314'));
});

test('Tài Xỉu dice, total, tài/xỉu and chẵn/lẻ follow the website logic', () => {
  assert.deepEqual(summary('tai-xiu', { cmd: 1004, d1: 3, d2: 6, d3: 6 }), {
    dice: [3, 6, 6], total: 15, taiXiu: 'tai', chanLe: 'le', triple: false, md5: null,
  });
  const result = normalize(byKey('tai-xiu'), [5, { cmd: 1003, sid: 1234, d1: 1, d2: 1, d3: 1 }]);
  assert.equal(result.kind, 'result');
  assert.equal(result.sessionId, 1234);
  assert.equal(result.result.triple, true);
  assert.equal(result.result.taiXiu, 'xiu');
});

test('Tài Xỉu MD5 keeps the commit hash and the rs string', () => {
  const payload = { cmd: 2006, sid: 9, d1: 6, d2: 3, d3: 6, md5: 'abc123', rs: '#S9_x{6-3-6}' };
  const result = normalize(byKey('tai-xiu-md5'), [5, payload]);
  assert.equal(result.result.md5, 'abc123');
  assert.equal(result.result.total, 15);
  assert.equal(result.payload.rs, '#S9_x{6-3-6}');
});

test('Xóc Đĩa Mini counts red faces and derives chẵn/lẻ from d1', () => {
  assert.deepEqual(summary('xoc-dia-mini', { cmd: 3006, d1: 2, d2: 0, d3: 0 }), { red: 2, white: 2, coins: 4, chanLe: 'chan' });
  assert.deepEqual(summary('xoc-dia-mini', { cmd: 3006, d1: 1, d2: 0, d3: 0 }), { red: 1, white: 3, coins: 4, chanLe: 'le' });
});

test('Keno Mini exposes the twenty drawn numbers', () => {
  const numbers = Array.from({ length: 20 }, (_, i) => i + 1);
  assert.deepEqual(summary('keno-mini', { cmd: 8006, dices: numbers }), { numbers, count: 20 });
});

test('Bầu Cua Mini uses eid 0..5, so 0 is Bầu rather than a missing die', () => {
  assert.deepEqual(summary('bau-cua-mini', { cmd: 9006, d1: 0, d2: 1, d3: 2 }), {
    dice: [0, 1, 2], faces: ['bau', 'cua', 'tom'],
  });
  assert.deepEqual(summary('bau-cua-mini', { cmd: 9006, d1: 5, d2: 0, d3: 3 }), {
    dice: [5, 0, 3], faces: ['nai', 'bau', 'ca'],
  });
});

test('Tài Xỉu 7 and 777 compare d1+d2 to seven and keep the mini slot', () => {
  assert.deepEqual(summary('tai-xiu-7', { cmd: 11006, d1: 3, d2: 1 }), {
    dice: [3, 1], total: 4, taiXiu: 'xiu', chanLe: 'chan', md5: null,
  });
  const seven = summary('tai-xiu-777', { cmd: 12006, d1: 6, d2: 1, mSS: [1, 4] });
  assert.equal(seven.total, 7);
  assert.equal(seven.taiXiu, 'hoa');
  assert.deepEqual(seven.miniSlot, [1, 4]);
});

test('Tài Xỉu Baccarat splits player and banker cards and names the winner', () => {
  const result = summary('tai-xiu-baccarat', { cmd: 13006, dices: { pd1: 6, pd2: 3, pd3: 5, bd1: 5, bd2: 2, bd3: 6 } });
  assert.deepEqual(result.player, [6, 3, 5]);
  assert.deepEqual(result.banker, [5, 2, 6]);
  assert.equal(result.playerTotal, 4);
  assert.equal(result.bankerTotal, 3);
  assert.equal(result.winner, 'player');
  assert.equal(result.natural, false);
});

test('Aviator result is the multiplier carried by END_GAME 100007', () => {
  assert.deepEqual(summary('aviator', { cmd: 100007, odd: 2.85, b: 19416156, eI: { jp: 57921968 } }), {
    multiplier: 2.85, prize: 19416156, jackpot: 57921968,
  });
});

test('C5, Ktek and Volta results keep the provider fields', () => {
  assert.deepEqual(summary('c5-sicbo-live', {
    command: 104, code: 101, result: '112', state: 'result', cards: null, playerCards: null, bankerCards: null,
    multipliers: { 'pair:35': 15 }, jackpot: null,
  }), {
    value: '112', state: 'result', cards: null, playerCards: null, bankerCards: null,
    multipliers: { 'pair:35': 15 }, jackpot: null,
  });
  assert.deepEqual(resultSummary(byKey('sicbo-phuong-hoang'), {
    command: 'result', lastGameResults: { diceResult: { dices: ['2', '2', '1'], score: '5', type: '4' } }, keyR: 'abc',
  }), { dice: [2, 2, 1], total: 5, score: 5, type: 4, keyR: 'abc' });
  assert.deepEqual(resultSummary(byKey('volta-md5'), { sessionId: 1, winner: 'Tottenham', proof: { h: 'x' } }), {
    winner: 'Tottenham', proof: { h: 'x' },
  });
  assert.equal(resultSummary(byKey('sicbo-phuong-hoang'), { command: 'result' }), null);
  assert.equal(resultSummary(byKey('c5-sicbo-live'), { command: 101, state: 'betting' }), null);
});

test('Adapters that label a payload as a result still get its summary', async t => {
  const directory = await mkdtemp(join(tmpdir(), 'b52-store-'));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const game = byKey('sicbo-phuong-hoang');
  const store = new Store({ directory });
  await store.init([game]);
  // Ktek payloads have command "result" but no numeric cmd, so the client
  // passes kind explicitly; the store must still derive the dice summary.
  store.ingest(game, {
    sessionId: '#1', command: 'result', lastGameResults: { diceResult: { dices: ['1', '2', '3'], score: '6', type: '4' } },
  }, 'provider-decoded', 'result');
  await store.flush();
  assert.deepEqual(store.games.get(game.key).results.at(-1).result, {
    dice: [1, 2, 3], total: 6, score: 6, type: 4, keyR: null,
  });
});

test('One round produces one stored result even when 1003 and 1004 both carry the dice', async t => {
  const directory = await mkdtemp(join(tmpdir(), 'b52-store-'));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const game = byKey('tai-xiu');
  const store = new Store({ directory });
  await store.init([game]);
  store.ingest(game, [5, { cmd: 1003, sid: 77, d1: 2, d2: 3, d3: 6 }]);
  store.ingest(game, [5, { cmd: 1004, sid: 77, d1: 2, d2: 3, d3: 6 }]);
  await store.flush();
  const state = store.state(game);
  assert.equal(state.results.length, 1);
  assert.equal(state.results[0].sessionId, 77);
  assert.equal(state.results[0].result.total, 11);
  assert.equal(state.status, 'streaming');
});

test('GameSocket logs in with the B52 frame then subscribes to the plugin', async () => {
  const sent = [];
  let options;
  class FakeSocket {
    constructor(url, opts) { this.url = url; this.readyState = 1; options = opts; this.handlers = {}; }
    on(event, handler) { this.handlers[event] = handler; }
    send(frame) { sent.push(JSON.parse(frame)); }
    close() {} terminate() {}
    emit(event, value) { this.handlers[event]?.(value); }
  }
  const game = byKey('bau-cua-mini');
  const store = { status() {}, ingest() {} };
  const session = { refresh: async () => ({}), token: 'session-token', wsToken: 'session-token' };
  const client = new GameSocket(game, session, store, { WebSocketClass: FakeSocket, reconnect: false });
  await client.connect();
  const socket = client.socket;
  socket.emit('open');
  assert.deepEqual(sent[0], [1, 'MiniGame', '', '', { agentId: '1', accessToken: 'session-token', reconnect: false }]);
  assert.equal(options.origin, b52Origin());
  socket.emit('message', Buffer.from(JSON.stringify([1, true, 0, 'uid', 'MiniGame', null])));
  assert.deepEqual(sent[1], ['6', 'MiniGame', 'gourdCrabMiniPlugin', { cmd: 9000 }]);
  client.stop();
});

test('Registry keys are unique and unknown keys fail before any network client starts', () => {
  assert.equal(games.length, 20);
  assert.equal(new Set(games.map(game => game.key)).size, games.length);
  assert.throws(() => selectGames('unknown-game'), /Unknown game key/);
  assert.deepEqual(selectGames('tai-xiu,aviator').map(game => game.key), ['tai-xiu', 'aviator']);
});

test('Read-only API serves health, game list and per-game results', async t => {
  const directory = await mkdtemp(join(tmpdir(), 'b52-api-'));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const game = byKey('tai-xiu');
  const store = new Store({ directory });
  await store.init([game]);
  store.ingest(game, [5, { cmd: 1004, sid: 5, d1: 4, d2: 5, d3: 6 }]);
  const server = await createApi(store, { host: '127.0.0.1', port: 0 });
  t.after(() => new Promise(resolve => server.close(resolve)));
  const base = `http://127.0.0.1:${server.address().port}`;
  const health = await (await fetch(`${base}/health`)).json();
  assert.equal(health.games.length, 1);
  assert.equal(health.games[0].status, 'streaming');
  const result = await (await fetch(`${base}/games/tai-xiu/results?limit=1`)).json();
  assert.equal(result.data.length, 1);
  assert.equal(result.data[0].result.total, 15);
  const missing = await fetch(`${base}/games/nope`);
  assert.equal(missing.status, 404);
});

import { parseArgs } from 'node:util';
import { Session } from './session.js';
import { httpLogin } from './login-http.js';
import { browserLogin } from './browser-login.js';
import { games, selectGames } from './games.js';
import { Store } from './store.js';
import { GameSocket } from './ws-client.js';
import { ProviderClient } from './provider-client.js';
import { SicboClient } from './sicbo-client.js';
import { C5LiveClient } from './c5live-client.js';
import { createApi } from './server.js';
import { redact } from './redact.js';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';

export async function run({ args = process.argv.slice(2), fixedGame = null, printEvents = false, defaultNoServer = false } = {}) {
  const { values, positionals } = parseArgs({
    args,
    allowPositionals: true,
    options: {
      games: { type: 'string' }, duration: { type: 'string', default: '0' }, port: { type: 'string' },
      server: { type: 'boolean' }, 'no-server': { type: 'boolean' }, stdout: { type: 'boolean' }, help: { type: 'boolean' },
      http: { type: 'boolean' }, headed: { type: 'boolean' },
    },
  });
  printEvents = printEvents || values.stdout;
  const info = printEvents ? console.error : console.log;
  const command = positionals[0] || 'collect';
  if (values.help) {
    console.log(fixedGame
      ? `Game: ${selectGames(fixedGame)[0].name} (${fixedGame})\nnode ${process.argv[1]} [--duration seconds] [--server] [--port 3003]\nDữ liệu JSONL ra stdout; thông báo ra stderr. Ctrl+C để dừng.`
      : 'npm start -- [--games all|tai-xiu,c5-bau-cua-live,...] [--duration seconds] [--port 3003] [--no-server] [--stdout]\nnpm run login [-- --http] [-- --headed]\nnpm run games\nLogin: Chromium điền form canvas (mặc định) hoặc HTTP login.aspx với --http\nB52 URL: B52_URL=https://play.b52.promo\nKtek: B52_SICBO_API / B52_SICBO_WS (eno gateway)');
    return;
  }
  if (command === 'games') { console.log(JSON.stringify((fixedGame ? selectGames(fixedGame) : games).map(({ key, name, gameId, adapter }) => ({ key, name, gameId, adapter })), null, 2)); return; }

  const file = process.env.B52_SESSION_FILE || 'sessions/b52-session.json';
  const loginOptions = { username: process.env.B52_USERNAME, password: process.env.B52_PASSWORD, file };
  const clients = []; let session, server, store, stopping = false;
  // Default flow is the real browser form; --http keeps the plain login.aspx
  // path available for headless servers and for troubleshooting.
  async function signIn() {
    if (values.http) return httpLogin({ username: loginOptions.username, password: loginOptions.password, file });
    return browserLogin({ ...loginOptions, headed: !!values.headed });
  }
  async function shutdown() {
    if (stopping) return; stopping = true;
    await Promise.all(clients.map(client => Promise.resolve().then(() => client.stop()).catch(() => {})));
    if (server) await new Promise(r => server.close(r));
    if (store) for (const state of store.games.values()) store.status(state, 'stopped');
    await store?.flush();
  }
  try {
    if (command === 'login') { session = await signIn(); info('Session saved locally.'); return; }
    if (command !== 'collect') throw new Error('Unknown command. Use collect, login, or games.');
    const duration = Number(values.duration), port = Number(values.port || process.env.B52_PORT || 3003);
    if (!Number.isFinite(duration) || duration < 0) throw new Error('duration must be a non-negative number');
    if (!Number.isInteger(port) || port < 0 || port > 65535) throw new Error('Invalid port');
    if (fixedGame && values.games && values.games !== fixedGame) throw new Error(`This file only reads ${fixedGame}. Run the file for the other game.`);
    const selected = selectGames(fixedGame || values.games || process.env.B52_GAMES || 'all').map(g => ({ ...g }));
    store = new Store({ directory: process.env.B52_DATA_DIR || 'data', onEvent: printEvents ? event => console.log(JSON.stringify(event)) : null });
    await store.init(selected);
    const needsAccount = selected.some(g => ['sicbo', 'c5live', 'sport', 'volta'].includes(g.adapter));
    if (needsAccount && loginOptions.username && loginOptions.password) session = await signIn();
    else { try { session = await Session.load(file); await session.refresh(); } catch (error) { if (!loginOptions.username || !loginOptions.password) throw error; session = await signIn(); } }
    for (const game of selected.filter(g => g.adapter === 'sicbo')) {
      clients.push(new SicboClient(game, session, store));
    }
    // The eno gateway accepts one provider socket per account at a time:
    // starting several Ktek tables at once leaves the later sockets stuck
    // before the Engine.IO handshake. Start them in sequence and wait for
    // real data (only Sicbo is registered today, but the guard stays).
    const ktekReady = (async () => {
      for (const sicbo of clients.filter(client => client instanceof SicboClient)) {
        await sicbo.start();
        await sicbo.waitForStreaming(15000);
        await new Promise(resolve => setTimeout(resolve, 2000));
      }
    })().catch(() => {});
    const groups = new Map();
    for (const game of selected.filter(g => g.adapter === 'ws')) {
      const key = game.url + '|' + game.zone;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(game);
    }
    for (const group of groups.values()) clients.push(new GameSocket(group, session, store, { password: process.env.B52_PASSWORD || '' }));
    for (const game of selected.filter(g => ['sport', 'volta'].includes(g.adapter))) clients.push(new ProviderClient(game, session, store));
    for (const game of selected.filter(g => g.adapter === 'c5live')) clients.push(new C5LiveClient(game, session, store));
    if (!values['no-server'] && (!defaultNoServer || values.server || values.port !== undefined)) {
      const host = process.env.B52_HOST || '127.0.0.1';
      server = await createApi(store, { host, port });
      info(`API listening on http://${host}:${server.address().port}`);
    }
    await Promise.all(clients.filter(c => !(c instanceof SicboClient)).map(c => c.start()));
    info(`Collecting ${selected.map(g => g.name).join(', ')}. Data directory: ${store.directory}`);
    const monitor = setInterval(() => info(JSON.stringify({ at: new Date().toISOString(), games: store.list() })), 15000);
    await new Promise(resolve => {
      const done = () => { clearInterval(monitor); resolve(); };
      process.once('SIGINT', done); process.once('SIGTERM', done);
      if (duration > 0) { const timer = setTimeout(done, duration * 1000); timer.unref(); }
    });
    info(JSON.stringify({ final: store.list() }));
    await shutdown();
  } catch (error) { console.error(String(redact(error.message))); await shutdown().catch(() => {}); process.exitCode = 1; }
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await run();

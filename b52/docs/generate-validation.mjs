import { readFile, readdir, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { games } from '../src/games.js';
import { resultSummary } from '../src/normalize.js';

const dataDirectory = process.env.B52_DATA_DIR || 'data';
const rows = [];
for (const game of games) {
  try {
    const state = JSON.parse(await readFile(`${dataDirectory}/${game.key}.json`, 'utf8'));
    const results = state.results ?? [];
    // Always derive the summary from the raw payload: the stored `result` may
    // come from an older collector version. Fall back to it only when the
    // payload no longer matches the current normaliser.
    const summaries = results.map(item => resultSummary(game, item.payload) ?? item.result).filter(Boolean);
    const last = results.at(-1) ?? null;
    rows.push({
      key: game.key,
      name: game.name,
      adapter: game.adapter,
      status: state.lastRunningStatus && state.lastRunningStatus !== 'stopped' ? state.lastRunningStatus : state.status,
      messages: state.messages ?? 0,
      lastDataAt: state.lastDataAt ?? null,
      results: results.length,
      normalizedResults: summaries.length,
      lastResult: last ? { sessionId: last.sessionId, command: last.command, result: resultSummary(game, last.payload) ?? last.result ?? null } : null,
      error: state.error ?? null,
    });
  } catch (error) {
    rows.push({ key: game.key, name: game.name, adapter: game.adapter, status: 'missing', error: error.code || error.message });
  }
}

const apiFiles = (await readdir(fileURLToPath(new URL('../', import.meta.url)))).filter(file => file.endsWith('api.js')).sort();
const streaming = rows.filter(row => row.status === 'streaming').length;
const withResults = rows.filter(row => row.normalizedResults > 0).length;
const document = {
  generatedAt: new Date().toISOString(),
  command: 'node --env-file=.env src/cli.js --games all --duration 200',
  login: process.env.B52_VALIDATION_LOGIN || 'Chromium form login (b52)',
  dataDirectory,
  summary: { total: rows.length, streaming, withResults, errors: rows.filter(row => row.error).length },
  games: rows,
  singleGame: { apiFiles: apiFiles.length, games: games.length, covered: apiFiles.length === games.length },
  tests: { command: 'node --test', files: ['test/core.test.js', 'test/browser-login.test.js', 'test/login-http.test.js', 'test/single-game.test.js'] },
};
await writeFile(fileURLToPath(new URL('./validation.json', import.meta.url)), JSON.stringify(document, null, 2) + '\n');
console.log(JSON.stringify(document.summary));

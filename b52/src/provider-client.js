import { getJson } from './http.js';
import { redact } from './redact.js';

const AGENT_ID = 13;
const withToken = (url, token) => { const u = new URL(url); u.searchParams.set('token', token); return u.href; };

export function decodeProviderResponse(value) {
  if (typeof value === 'string') {
    if (!value) throw new Error('Provider returned an empty response');
    value = JSON.parse(value);
  }
  if (!value || typeof value !== 'object') throw new Error('Provider response is not game data');
  return value;
}

export class ProviderClient {
  constructor(game, session, store, { pollMs = 10000, request = getJson } = {}) {
    Object.assign(this, { game, session, store, pollMs, request });
    this.stopped = false; this.meta = null; this.timer = null; this.polls = 0; this.ticking = false;
  }
  async start() { this.stopped = false; await this.tick(); if (!this.stopped) this.timer = setInterval(() => this.tick(), this.pollMs); }
  async setup() {
    await this.session.refresh();
    this.meta = { token: this.session.token, obtainedAt: Date.now() };
    if (this.game.adapter === 'sport') {
      const settings = await getJson(`https://gali.sb21.net/setting?agentId=${AGENT_ID}`);
      this.meta.api = settings.domains.urlHomeExposeService;
    } else if (this.game.adapter === 'volta') {
      const settings = await getJson(`https://gali.sb21.net/volta/setting?agentId=${AGENT_ID}`);
      this.meta.api = settings.domains.expose;
      await getJson(withToken(this.meta.api + '/user/getUserByToken', this.meta.token));
    } else throw new Error('Unsupported provider adapter');
  }
  async tick() {
    if (this.stopped || this.ticking) return;
    this.ticking = true;
    try {
      if (!this.meta || Date.now() - this.meta.obtainedAt > 10 * 60 * 1000) await this.setup();
      const { api, token } = this.meta;
      if (this.game.adapter === 'sport') {
        for (const isLive of [true, false]) {
          const data = await getJson(withToken(`${api}/event/get-event-market?lang=vi&agentId=${AGENT_ID}&days=2&isLive=${isLive}&sportId=1`, token));
          this.store.ingest(this.game, { isLive, data }, 'https', 'snapshot');
        }
      } else if (this.game.adapter === 'volta') {
        const headers = { token };
        const data = decodeProviderResponse(await this.request(withToken(`${api}/volta?lang=vi&agentId=${AGENT_ID}`, token), { headers }));
        this.store.ingest(this.game, { data }, 'https', 'snapshot');
        if (this.polls % 3 === 0) {
          const date = encodeURIComponent(new Date().toISOString());
          const history = decodeProviderResponse(await this.request(`${api}/volta/history?check-total=true&fromDate=${date}&index=0&matchType=4&size=30&timezoneOffset=-420`, { headers }));
          const rows = Array.isArray(history) ? history : (history['1'] || []);
          this.store.ingest(this.game, { history: rows, total: history['0'] ?? null }, 'https-history', 'history');
          for (const row of rows) {
            if (row && typeof row === 'object' && row['10'] != null) {
              this.store.ingest(this.game, { sessionId: row['10'], winner: row['11'] ?? null, proof: row['13'] ?? null, raw: row, command: 'historical-result' }, 'https-history', 'result');
            }
          }
        }
      }
      this.polls++;
    } catch (error) {
      this.store.status(this.game, 'error', redact(error.message));
      this.meta = null;
    } finally { this.ticking = false; }
  }
  async stop() {
    this.stopped = true;
    clearInterval(this.timer);
    while (this.ticking) await new Promise(r => setTimeout(r, 25));
    this.store.status(this.game, 'stopped');
  }
}

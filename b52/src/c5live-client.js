import WebSocket from 'ws';
import { HttpsProxyAgent } from 'https-proxy-agent';
import { redact } from './redact.js';
import { randomBytes } from 'node:crypto';
import { postForm } from './http.js';
import { b52Origin, b52ApiOrigin } from './b52-url.js';

// Creator-5 live-stream tables (B52 C5 games) run on the streamingtp
// platform, not on the brand WS. The game socket is an anonymous observer feed:
// the web client sends no login frame and the URL carries only
// gameId/tableId (verified in Chromium against the live tables and with a
// plain Node socket). Frames are JSON:
//   code 100  snapshot: current round + history[{roundId,roundNumber,result}]
//   code 101  per-second state updates (betting/waiting/locked/starting/...)
//   code 104  round result announcement
//   code 106/109/114  bets history / top winners / top tips (ignored here)
// Some tables also expect a history request on open:
//   code 211 {tableId,gameId} and/or code 216 {type:'day',date:YYYY-MM-DD}
// Those requests have no distinct reply code; code 100 already carries the
// recent history, so sending them is optional but kept to mirror the client.
const TERMINAL_STATES = new Set(['result', 'showresults', 'end', 'ended', 'finished', 'settled']);

export function cleanC5Frame(frame) {
  if (!frame || typeof frame !== 'object') return frame;
  const { user, user_uuid, balance, wallets, ...rest } = frame;
  return rest;
}

function basePayload(frame, command) {
  return {
    sessionId: frame.roundNumber ?? frame.roundId ?? null,
    command,
    code: frame.code ?? command,
    providerRoundId: frame.roundId ?? null,
    state: frame.state ?? null,
    result: frame.result ?? null,
  };
}

export function c5Events(frame, roundNumbers = new Map()) {
  if (!frame || typeof frame !== 'object' || Array.isArray(frame)) return [];
  if (frame.roundId && frame.roundNumber !== undefined) roundNumbers.set(frame.roundId, frame.roundNumber);
  const clean = cleanC5Frame(frame);
  if (frame.code === 100) {
    const events = [{
      source: 'wss', kind: 'snapshot',
      payload: {
        ...basePayload(frame, 100),
        history: Array.isArray(frame.history) ? frame.history : [],
        raw: clean,
      },
    }];
    for (const item of frame.history || []) {
      if (!item || typeof item !== 'object') continue;
      events.push({
        source: 'https-history', kind: 'result',
        payload: {
          sessionId: item.roundNumber ?? item.roundId ?? null,
          command: 104, code: 104,
          providerRoundId: item.roundId ?? null,
          result: item.result ?? null,
          multipliers: item.multipliers ?? null,
          minislot: item.minislot ?? null,
          raw: item,
        },
      });
    }
    return events;
  }
  if (frame.code === 101) {
    const payload = {
      ...basePayload(frame, 101),
      timer: frame.timer ?? null,
      dealerName: frame.dealerName ?? null,
      players: frame.players ?? null,
      tableBets: frame.tableBets ?? null,
      jackpotAmounts: frame.jackpotAmounts ?? null,
      multipliers: frame.multipliers ?? null,
      cards: frame.cards ?? null,
      playerCards: frame.playerCards ?? null,
      bankerCards: frame.bankerCards ?? null,
      lastRoundId: frame.lastRoundId ?? null,
      raw: clean,
    };
    const events = [{ source: 'wss', kind: 'snapshot', payload }];
    if (frame.result != null && TERMINAL_STATES.has(String(frame.state || '').toLowerCase())) {
      events.push({
        source: 'wss', kind: 'result',
        payload: {
          ...basePayload(frame, 104),
          cards: frame.cards ?? null,
          playerCards: frame.playerCards ?? null,
          bankerCards: frame.bankerCards ?? null,
          multipliers: frame.multipliers ?? null,
          raw: clean,
        },
      });
    }
    return events;
  }
  if (frame.code === 104) {
    return [{
      source: 'wss', kind: 'result',
      payload: {
        sessionId: frame.roundNumber ?? roundNumbers.get(frame.roundId) ?? frame.roundId ?? null,
        command: 104, code: 104,
        providerRoundId: frame.roundId ?? null,
        result: frame.result ?? null,
        cards: frame.cards ?? null,
        playerCards: frame.playerCards ?? null,
        bankerCards: frame.bankerCards ?? null,
        multipliers: frame.multipliers ?? null,
        minislot: frame.minislot ?? null,
        jackpot: frame.jackpot ?? null,
        isJackpot: frame.isJackpot ?? null,
        winOptions: frame.win_options ?? null,
        raw: clean,
      },
    }];
  }
  return [];
}

export class C5LiveClient {
  constructor(game, session, store, { WebSocketClass = WebSocket, origin = null, reconnect = true, openTimeoutMs = 20000 } = {}) {
    Object.assign(this, { game, session, store, WebSocketClass, origin, reconnect, openTimeoutMs });
    this.stopped = false;
    this.attempt = 0;
    this.generation = 0;
    this.timer = null;
    this.socket = null;
    this.roundNumbers = new Map();
    this.providerToken = null;
    this.providerUserId = null;
  }

  // B52 C5 sockets expect the eno provider token (exchanged from the B52
  // session token), unlike the anonymous 789club tables.
  async ensureProviderToken() {
    if (this.providerToken) return this.providerToken;
    await this.session.refresh();
    const ssid = randomBytes(16).toString('hex');
    const device = JSON.stringify({ os: 'Windows', osVersion: '', platform: 'DESKTOP_BROWSER', browser: 'chrome', browserVersion: '131.0.0.0', language: 'vi', ssid });
    const origin = this.origin || b52Origin();
    const resp = await postForm(`${b52ApiOrigin()}/v2/auth/token/login`, { token: this.session.token, device }, {
      headers: { referer: `${origin}/`, 'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36' },
    });
    if (!resp?.data?.token) throw new Error('C5 provider token unavailable');
    this.providerToken = resp.data.token;
    this.providerUserId = resp.data.userId || null;
    return this.providerToken;
  }

  providerUrl() {
    return `wss://${this.game.providerHost}/ws?token=${encodeURIComponent(this.providerToken)}&tableId=${this.game.tableId}&gameId=${this.game.providerGameId}`;
  }

  async start() { this.stopped = false; return this.connect(); }

  openRequests() {
    const today = new Date().toISOString().slice(0, 10);
    return (this.game.openRequests || []).map(req => ({
      ...req,
      ...(req.date === 'TODAY' ? { date: today } : {}),
    }));
  }

  async connect() {
    if (this.stopped) return;
    const generation = ++this.generation;
    if (this.timer) { clearTimeout(this.timer); this.timer = null; }
    this.store.status(this.game, 'connecting');
    try {
      await this.ensureProviderToken();
      if (this.stopped || generation !== this.generation) return;
      const proxy = process.env.HTTPS_PROXY || process.env.HTTP_PROXY;
      this.socket = new this.WebSocketClass(this.providerUrl(), {
        ...(proxy ? { agent: new HttpsProxyAgent(proxy) } : {}),
        origin: this.origin || b52Origin(),
        handshakeTimeout: this.openTimeoutMs,
        maxPayload: 10 * 1024 * 1024,
      });
      const socket = this.socket;
      socket.on('open', () => {
        if (this.stopped || generation !== this.generation) return;
        this.attempt = 0;
        for (const req of this.openRequests()) socket.send(JSON.stringify(req));
      });
      socket.on('message', data => {
        if (this.stopped || generation !== this.generation) return;
        let frame;
        try { frame = JSON.parse(data.toString()); } catch { return; }
        for (const event of c5Events(frame, this.roundNumbers)) {
          this.store.ingest(this.game, event.payload, event.source, event.kind);
        }
      });
      socket.on('error', error => {
        if (generation === this.generation) this.store.status(this.game, 'error', redact(error.message));
      });
      socket.on('close', () => {
        if (this.stopped || generation !== this.generation) return;
        this.providerToken = null;
        this.store.status(this.game, 'disconnected');
        if (this.reconnect) {
          const delay = Math.min(30000, 1000 * 2 ** Math.min(this.attempt++, 5));
          this.timer = setTimeout(() => this.connect(), delay);
        }
      });
    } catch (error) {
      this.store.status(this.game, 'error', redact(error.message));
      if (this.reconnect && !this.stopped) this.timer = setTimeout(() => this.connect(), 15000);
    }
  }

  stop() {
    this.stopped = true;
    this.generation++;
    if (this.timer) clearTimeout(this.timer);
    this.socket?.terminate();
    this.store.status(this.game, 'stopped');
  }
}

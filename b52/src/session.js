import { readFile, mkdir, writeFile, rename, chmod } from 'node:fs/promises';
import { dirname } from 'node:path';
import { randomBytes } from 'node:crypto';
import { getJson } from './http.js';
import { b52LoginOrigin } from './b52-url.js';

export function normalizeAuth(item) {
  return {
    token: item.token,
    sessionId: item.session_id || null,
    id: item.id ?? null,
    username: item.username || null,
    displayName: item.fullname || null,
    avatar: item.avatar || null,
    expiresAt: Date.now() + 50 * 60 * 1000,
    obtainedAt: Date.now(),
  };
}

export async function loginRequest({ username, password, request = getJson }) {
  const response = await request(`${b52LoginOrigin()}/user/login.aspx`, {
    method: 'POST',
    body: {
      username, password, app_id: 'b52.promo', os: 'Windows', device: 'Computer',
      browser: 'chrome', fg: randomBytes(16).toString('hex'), version: '1.92.0', aff_id: 'b52',
    },
  });
  const item = Array.isArray(response?.data) ? response.data[0] : response?.data;
  if (!item?.token) throw new Error(`B52 login rejected${response?.message ? `: ${response.message}` : ''}`);
  return normalizeAuth(item);
}

export class Session {
  constructor(auth, { file, username, password, request = loginRequest } = {}) {
    this.auth = auth || {};
    this.file = file;
    this.loginUsername = username || auth?.username || null;
    this.loginPassword = password || null;
    this.request = request;
    this.refreshing = null;
    this.saving = Promise.resolve();
  }
  static async load(file, options = {}) { return new Session(JSON.parse(await readFile(file, 'utf8')), { ...options, file }); }
  get token() { return this.auth.token || null; }
  get wsToken() { return this.token; }
  get username() { return this.auth.username || ''; }
  get expiresAt() { return Number(this.auth.expiresAt) || 0; }
  async save() {
    if (!this.file) return;
    const body = JSON.stringify(this.auth, null, 2);
    this.saving = this.saving.catch(() => {}).then(async () => {
      await mkdir(dirname(this.file), { recursive: true, mode: 0o700 });
      const temporary = `${this.file}.tmp`;
      await writeFile(temporary, body, { mode: 0o600 });
      await chmod(temporary, 0o600);
      await rename(temporary, this.file);
    });
    return this.saving;
  }
  async refresh({ force = false } = {}) {
    if (!force && this.token && this.expiresAt > Date.now() + 60000) return this.auth;
    if (this.refreshing) return this.refreshing;
    this.refreshing = this.#login().finally(() => { this.refreshing = null; });
    return this.refreshing;
  }
  async #login() {
    if (!this.loginUsername || !this.loginPassword) throw new Error('Session expired. Run npm run login.');
    this.auth = await this.request({ username: this.loginUsername, password: this.loginPassword });
    await this.save();
    return this.auth;
  }
}

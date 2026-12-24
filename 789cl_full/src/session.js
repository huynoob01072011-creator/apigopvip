import { readFile, mkdir, writeFile, rename, chmod } from 'node:fs/promises';
import { dirname } from 'node:path';
import { getJson, unwrapAuthentication } from './http.js';
import { c789ApiOrigin, normalizeC789Url } from './c789-url.js';
export class Session {
  constructor(auth, { file, apiOrigin = c789ApiOrigin(), request = getJson } = {}) { this.auth = unwrapAuthentication(auth); this.file = file; this.apiOrigin = normalizeC789Url(apiOrigin, 'C789_API_ORIGIN'); this.refreshing = null; this.request=request; this.saving=Promise.resolve(); }
  static async load(file, options = {}) { return new Session(JSON.parse(await readFile(file, 'utf8')), { ...options, file }); }
  get token() { return this.auth.accessToken; }
  get wsToken() { return this.auth.wsToken || this.auth.info?.wsToken; }
  get username() { return this.auth.info?.username || ''; }
  get expiresAt() { return Number(this.auth.expireIn) || 0; }
  async save() {
    if (!this.file) return;
    const body=JSON.stringify(this.auth,null,2);
    this.saving=this.saving.catch(()=>{}).then(async()=>{
      await mkdir(dirname(this.file), { recursive: true, mode: 0o700 });
      const temporary = `${this.file}.tmp`;
      await writeFile(temporary, body, { mode: 0o600 });
      await chmod(temporary, 0o600); await rename(temporary, this.file);
    });
    return this.saving;
  }
  async refresh({ force = false } = {}) {
    if (!force && this.expiresAt > Date.now() + 60000) return this.auth;
    if (this.refreshing) return this.refreshing;
    this.refreshing = this.#refresh().finally(() => { this.refreshing = null; });
    return this.refreshing;
  }
  async #refresh() {
    try {
      this.auth=unwrapAuthentication(await this.request(`${this.apiOrigin}/id?command=loginAccessToken`,{token:this.token}));
    } catch {
      const refreshToken=this.auth.refreshToken||this.auth.info?.refreshToken;
      if(!refreshToken)throw new Error('Session expired. Run npm run login.');
      const url=new URL(`${this.apiOrigin}/id`);url.searchParams.set('command','refreshToken');url.searchParams.set('refreshToken',refreshToken);
      const response=await this.request(url.href,{token:this.token});
      if(response.status!==0||!response.data?.accessToken)throw new Error('Session renewal rejected. Run npm run login.');
      this.auth=unwrapAuthentication(await this.request(`${this.apiOrigin}/id?command=loginAccessToken`,{token:response.data.accessToken}));
    }
    await this.save();return this.auth;
  }
  loginOptions(extra = {}) { return { info: JSON.stringify(this.auth.info), signature: this.auth.signature, ...extra }; }
}

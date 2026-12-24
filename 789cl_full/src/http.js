import { fetch, EnvHttpProxyAgent } from 'undici';
const dispatcher = new EnvHttpProxyAgent();
export async function getJson(url, { token, headers = {}, method = 'GET', body, signal, timeoutMs = 20000 } = {}) {
  const response = await fetch(url, { dispatcher, method, signal: signal || AbortSignal.timeout(timeoutMs), headers: {
    accept: 'application/json', ...(token ? { authorization: token } : {}), ...(body ? { 'content-type': 'application/json' } : {}), ...headers
  }, ...(body ? { body: JSON.stringify(body) } : {}) });
  if (!response.ok) throw new Error(`HTTP ${response.status} at ${new URL(url).origin}${new URL(url).pathname}`);
  return response.json();
}
export async function postForm(url, body, { headers = {}, signal, timeoutMs = 20000 } = {}) {
  const response = await fetch(url, { dispatcher, method: 'POST', signal: signal || AbortSignal.timeout(timeoutMs), headers: {
    accept: 'application/json', 'content-type': 'application/x-www-form-urlencoded', ...headers
  }, body: new URLSearchParams(body).toString() });
  if (!response.ok) throw new Error(`HTTP ${response.status} at ${new URL(url).origin}${new URL(url).pathname}`);
  return response.json();
}
export function unwrapAuthentication(value) {
  for (let i = 0; i < 5 && value && typeof value === 'object'; i++) {
    if (value.accessToken && value.info && value.signature) return value;
    value = value.data;
  }
  throw new Error('Missing accessToken/info/signature in session response');
}

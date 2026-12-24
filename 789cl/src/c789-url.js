// 789club rotates its web domain. Keep the current domain in ONE place (.env:
// C789_URL) instead of editing code: the Origin header sent to game/provider
// sockets derives from it.
// More specific variables still win when set:
//   C789_API_ORIGIN    login/refresh API host (api.atpman.net, independent of the web domain)
//   C789_WEB_URL       login page used by the browser flow
export const DEFAULT_C789_URL = 'https://play.789club.hamburg';
export const DEFAULT_API_ORIGIN = 'https://api.atpman.net';

function parseUrl(value, label) {
  const raw = String(value || '').trim();
  if (!raw) throw new Error(`Invalid ${label}: empty`);
  try {
    const url = new URL(/^https?:\/\//i.test(raw) ? raw : `https://${raw}`);
    if (!['http:', 'https:'].includes(url.protocol)) throw new Error('unsupported protocol');
    return url;
  } catch {
    throw new Error(`Invalid ${label}: ${raw}. Example: ${label === 'C789_URL' ? DEFAULT_C789_URL : DEFAULT_API_ORIGIN}`);
  }
}

// Origin only (scheme + host[:port]); path/query/trailing slash are dropped,
// so "play.789club.example.com/", "https://play.789club.example.com/?affId=789"
// and "https://play.789club.example.com:443/path" all normalize the same way.
export function normalizeC789Url(value, label = 'C789_URL') {
  return parseUrl(value, label).origin;
}

export function c789Origin() {
  return normalizeC789Url(process.env.C789_URL || DEFAULT_C789_URL);
}

export function c789ApiOrigin() {
  return normalizeC789Url(process.env.C789_API_ORIGIN || DEFAULT_API_ORIGIN, 'C789_API_ORIGIN');
}

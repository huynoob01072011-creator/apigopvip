export const DEFAULT_B52_URL = 'https://play.b52.promo';
export const DEFAULT_LOGIN_ORIGIN = 'https://bfivegwlog.gwtenkges.com';
export const DEFAULT_API_ORIGIN = 'https://api.wsmt8g.cc';

function parseUrl(value, label) {
  const raw = String(value || '').trim();
  if (!raw) throw new Error(`Invalid ${label}: empty`);
  try {
    const url = new URL(/^https?:\/\//i.test(raw) ? raw : `https://${raw}`);
    if (!['http:', 'https:'].includes(url.protocol)) throw new Error('unsupported protocol');
    return url;
  } catch {
    throw new Error(`Invalid ${label}: ${raw}. Example: ${label === 'B52_URL' ? DEFAULT_B52_URL : DEFAULT_API_ORIGIN}`);
  }
}

export function normalizeB52Url(value, label = 'B52_URL') {
  return parseUrl(value, label).origin;
}

export function b52Origin() {
  return normalizeB52Url(process.env.B52_URL || DEFAULT_B52_URL);
}

export function b52LoginOrigin() {
  return normalizeB52Url(process.env.B52_LOGIN_ORIGIN || DEFAULT_LOGIN_ORIGIN, 'B52_LOGIN_ORIGIN');
}

export function b52ApiOrigin() {
  return normalizeB52Url(process.env.B52_API_ORIGIN || DEFAULT_API_ORIGIN, 'B52_API_ORIGIN');
}

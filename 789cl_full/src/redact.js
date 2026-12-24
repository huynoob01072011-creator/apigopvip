const sensitive = /password|passwd|token|authorization|cookie|secret|signature|code_verifier/i;
export function redact(value, key = '') {
  if (sensitive.test(key) || (key === 'code' && typeof value === 'string')) return '[REDACTED]';
  if (Array.isArray(value)) return value.map((v, i) => value[0] === 1 && typeof value[1] === 'string' && i === 3 ? '[REDACTED]' : redact(v));
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([k,v]) => [k, redact(v,k)]));
  if (typeof value === 'string') {
    try { if (/^[\[{]/.test(value)) return redact(JSON.parse(value)); } catch {}
    try {
      if (/^(https?|wss?):\/\//.test(value)) {
        const u = new URL(value);
        for (const name of u.searchParams.keys()) if (sensitive.test(name) || name === 'code' || (name === 'data' && u.pathname.includes('/auth/authorize'))) u.searchParams.set(name, '[REDACTED]');
        return u.href;
      }
    } catch {}
    return value.replace(/eyJ[\w-]{10,}\.[\w-]+\.[\w-]+/g, '[REDACTED_JWT]');
  }
  return value;
}

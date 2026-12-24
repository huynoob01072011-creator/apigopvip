/**
 * api_server.js — Đọc TRỰC TIẾP từ file JSON gốc của b52, apisun (Sunwin), 789cl (789Club)
 * và chuyển đổi sang định dạng gọn giống các game khác:
 *   [{"phien": 1809100, "xuc_xac": "2 + 4 + 1 = 7", "ket_qua": "Xỉu"}, ...]
 *
 * Không sửa bất kỳ file gốc nào trong b52/, apisun/, 789cl/.
 * Chạy: node api_server.js
 */
const http = require('http');
const fs = require('fs');
const path = require('path');

const ROOT = __dirname;
const PORT = Number(process.env.PORT || 5000);

const BRANDS = {
  b52: 'b52',
  b52club: 'b52',
  apisun: 'apisun',
  sunwin: 'apisun',
  sun: 'apisun',
  '789cl': '789cl',
  '789club': '789cl',
  '789': '789cl',
};
const CANONICAL_BRANDS = ['b52', 'apisun', '789cl'];

function listGameFiles(brand) {
  const dir = path.join(ROOT, brand, 'data');
  if (!fs.existsSync(dir)) return [];
  return fs
    .readdirSync(dir)
    .filter((f) => f.endsWith('.json'))
    .map((f) => f.slice(0, -5))
    .sort();
}

function readOriginalJson(brand, game) {
  const safe = String(game || '').replace(/[^a-zA-Z0-9_-]/g, '');
  const filePath = path.join(ROOT, brand, 'data', `${safe}.json`);
  if (!fs.existsSync(filePath)) return null;
  try {
    return JSON.parse(fs.readFileSync(filePath, 'utf8'));
  } catch {
    return null;
  }
}

function diceOutcome(d1, d2, d3, isSicbo = false) {
  const total = d1 + d2 + d3;
  if (isSicbo && d1 === d2 && d2 === d3) return 'Bão';
  return total >= 11 ? 'Tài' : 'Xỉu';
}

function parseThreeDiceString(str) {
  if (str == null) return null;
  const s = String(str).trim();
  const commaParts = s.split(/[,\-\s]+/).filter(Boolean);
  if (commaParts.length === 3 && commaParts.every((p) => /^[1-6]$/.test(p))) {
    return commaParts.map(Number);
  }
  if (/^[1-6]{3}$/.test(s)) {
    return [Number(s[0]), Number(s[1]), Number(s[2])];
  }
  return null;
}

function extractEntry(game, entry) {
  if (!entry || typeof entry !== 'object') return null;
  const item = entry.item && typeof entry.item === 'object' ? entry.item : null;
  const payload = entry.payload && typeof entry.payload === 'object' ? entry.payload : null;
  const resultObj = entry.result && typeof entry.result === 'object' ? entry.result : null;

  let phien = item?.roundNumber ?? entry.sessionId ?? item?.sid ?? item?.sessionId ?? payload?.sessionId ?? payload?.sid ?? null;
  if (typeof phien === 'string' && /^#\d+$/.test(phien)) {
    phien = Number(phien.slice(1));
  } else if (typeof phien === 'string' && /^\d+$/.test(phien)) {
    phien = Number(phien);
  }

  const isSicbo = game.includes('sicbo');

  // 1. Standard 3-dice item: { d1, d2, d3 } (used by tai-xiu, tai-xiu-md5, bau-cua-mini, etc.)
  if (item && item.d1 != null && item.d2 != null && item.d3 != null && !game.includes('xoc-dia') && !game.includes('bau-cua')) {
    const [d1, d2, d3] = [Number(item.d1), Number(item.d2), Number(item.d3)];
    if ([d1, d2, d3].every((n) => n >= 1 && n <= 6)) {
      const tong = d1 + d2 + d3;
      return { phien, xuc_xac: `${d1} + ${d2} + ${d3} = ${tong}`, ket_qua: diceOutcome(d1, d2, d3, isSicbo) };
    }
  }

  // 2. 2-dice games: tai-xiu-7 / tai-xiu-777
  if (game === 'tai-xiu-7' || game === 'tai-xiu-777') {
    let d = null;
    if (Array.isArray(resultObj?.dice) && resultObj.dice.length === 2) d = resultObj.dice.map(Number);
    else if (item?.d1 != null && item?.d2 != null) d = [Number(item.d1), Number(item.d2)];
    if (d) {
      const total = d[0] + d[1];
      return { phien, xuc_xac: `${d[0]} + ${d[1]} = ${total}`, ket_qua: total >= 7 ? 'Tài' : 'Xỉu' };
    }
  }

  // 3. result.dice array (e.g. b52 sicbo-phuong-hoang)
  if (Array.isArray(resultObj?.dice) && resultObj.dice.length === 3) {
    const [d1, d2, d3] = resultObj.dice.map(Number);
    if ([d1, d2, d3].every((n) => n >= 1 && n <= 6)) {
      const tong = d1 + d2 + d3;
      return { phien, xuc_xac: `${d1} + ${d2} + ${d3} = ${tong}`, ket_qua: diceOutcome(d1, d2, d3, isSicbo) };
    }
  }

  // 4. 3-dice string in payload.resultRaw / payload.result / result.value (c5-sicbo-live, c5-tai-xiu-jackpot, tai-xiu-live)
  if (game.includes('sicbo') || game.includes('tai-xiu')) {
    const rawStr = payload?.resultRaw ?? payload?.result ?? resultObj?.value ?? item?.result ?? item?.resultRaw ?? (typeof entry.item === 'string' ? entry.item : null);
    const parsed = parseThreeDiceString(rawStr);
    if (parsed) {
      const [d1, d2, d3] = parsed;
      const tong = d1 + d2 + d3;
      return { phien, xuc_xac: `${d1} + ${d2} + ${d3} = ${tong}`, ket_qua: diceOutcome(d1, d2, d3, isSicbo) };
    }
  }

  // 5. All other games: keep phien + original ket_qua value
  let kq =
    resultObj?.value ??
    resultObj?.winner ??
    payload?.result ??
    payload?.resultRaw ??
    payload?.rt ??
    item?.resultRaw ??
    item?.odd ??
    item?.dices ??
    entry.item ??
    null;

  if (phien == null && kq == null) return null;
  return { phien, ket_qua: kq };
}

function convertOriginalHistory(brand, game, limit = 10) {
  const raw = readOriginalJson(brand, game);
  if (!raw) return null;
  const hist = Array.isArray(raw.history) ? raw.history : [];
  const byPhien = new Map();
  const anonymous = [];

  for (const entry of hist) {
    const row = extractEntry(game, entry);
    if (!row) continue;
    if (row.phien != null) {
      byPhien.set(String(row.phien), row);
    } else {
      anonymous.push(row);
    }
  }

  let rows;
  if (byPhien.size > 0) {
    rows = Array.from(byPhien.values()).sort((a, b) => {
      const an = Number(a.phien);
      const bn = Number(b.phien);
      if (!Number.isNaN(an) && !Number.isNaN(bn)) return bn - an;
      return String(b.phien).localeCompare(String(a.phien));
    });
  } else {
    rows = anonymous.reverse();
  }

  return rows.slice(0, limit);
}

function sendJson(res, status, data) {
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Access-Control-Allow-Origin': '*',
  });
  res.end(JSON.stringify(data, null, 2));
}

function startServer() {
  const server = http.createServer((req, res) => {
    const u = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
    const parts = u.pathname.split('/').filter(Boolean);
    const limit = Math.max(1, Math.min(Number(u.searchParams.get('limit') || 10), 200));

    if (parts.length === 0) {
      const endpoints = {};
      for (const b of CANONICAL_BRANDS) {
        endpoints[b] = listGameFiles(b).map((g) => `/api/${b}/${g}?limit=10`);
      }
      return sendJson(res, 200, {
        service: 'B52 + Sunwin + 789Club — Đọc trực tiếp từ JSON gốc',
        aliases: { sunwin: 'apisun', '789club': '789cl' },
        endpoints: {
          all: '/api/all?limit=10',
          raw: '/api/raw/<brand>/<game>',
          simple: '/api/<brand>/<game>?limit=10',
        },
        games: endpoints,
      });
    }

    if (parts[0] === 'api' && parts[1] === 'all' && parts.length === 2) {
      const out = {};
      for (const b of CANONICAL_BRANDS) {
        out[b] = {};
        for (const g of listGameFiles(b)) {
          out[b][g] = convertOriginalHistory(b, g, limit);
        }
      }
      return sendJson(res, 200, out);
    }

    if (parts[0] === 'api' && parts[1] === 'raw' && parts.length === 4) {
      const brand = BRANDS[parts[2].toLowerCase()];
      if (!brand) return sendJson(res, 404, { error: 'Brand không hợp lệ (b52, apisun/sunwin, 789cl/789club).' });
      const data = readOriginalJson(brand, parts[3]);
      if (!data) return sendJson(res, 404, { error: `Không tìm thấy ${brand}/data/${parts[3]}.json` });
      return sendJson(res, 200, data);
    }

    if (parts[0] === 'api' && parts.length === 3) {
      const brand = BRANDS[parts[1].toLowerCase()];
      if (!brand) return sendJson(res, 404, { error: 'Brand không hợp lệ (b52, apisun/sunwin, 789cl/789club).' });
      const rows = convertOriginalHistory(brand, parts[2], limit);
      if (rows === null) return sendJson(res, 404, { error: `Không tìm thấy ${brand}/data/${parts[2]}.json` });
      return sendJson(res, 200, rows);
    }

    return sendJson(res, 404, { error: 'Endpoint không tồn tại.' });
  });

  server.listen(PORT, '0.0.0.0', () => {
    console.log(`✅ API đọc JSON gốc đang chạy tại http://127.0.0.1:${PORT}`);
  });
}

if (require.main === module) {
  startServer();
}

module.exports = { convertOriginalHistory, readOriginalJson, listGameFiles };

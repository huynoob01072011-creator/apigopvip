// B52 frame normalisation.
//
// MiniGame payloads arrive as [5, {...}] and carry only a cmd (no gid), so the
// socket routes them by cmdRanges. Result fields were verified against live
// frames captured from the real tables:
//   1003/1004  Tài Xỉu          d1..d3 dice faces
//   2006       Tài Xỉu MD5      d1..d3 + md5 + rs (commit string)
//   3006       Xóc Đĩa Mini     d1 = số mặt đỏ (0..4), d2/d3 unused
//   8006       Keno Mini        dices = 20 số 1..80
//   9006       Bầu Cua Mini     d1..d3 = eid 0..5 (Bầu, Cua, Tôm, Cá, Gà, Nai)
//   11006      Tài Xỉu 7        d1,d2 + md5 + rs
//   12006      Tài Xỉu 777      d1,d2 + mSS (2 mini-slot) + md5 + rs
//   13006      Tài Xỉu Baccarat dices {pd1..pd3, bd1..bd3} + md5 + rs
//   100007     Aviator          odd = hệ số nổ
// The website code reads the same fields (d1/d2/d3 for dice, d1%2 for chẵn/lẻ
// in Xóc Đĩa, d1+d2 compared to 7 in Tài Xỉu 7/777), so the derived labels
// below follow the client logic rather than a guess.

export const BAU_CUA_FACES = ['bau', 'cua', 'tom', 'ca', 'ga', 'nai'];

export function extractPayload(frame) {
  if (Array.isArray(frame) && frame[0] === 5 && frame[1] && typeof frame[1] === 'object') return frame[1];
  if (frame && typeof frame === 'object' && !Array.isArray(frame)) return frame;
  return null;
}

export function classify(game, payload) {
  const command = payload.cmd ?? payload.command ?? payload.t ?? payload.type;
  if (game.resultCommands?.includes(Number(command)) || payload.status === 'ENDED' || payload.ended === true) return 'result';
  if (game.historyCommands?.includes(Number(command))) return 'history';
  if (game.snapshotCommands?.includes(Number(command))) return 'snapshot';
  return 'update';
}

export function sessionId(payload) {
  return payload.sessionId ?? payload.sid ?? payload.roundId ?? payload.round?.id ?? payload.eventId ?? payload.id
    ?? (typeof payload.d === 'string' && /^BC\d+$/.test(payload.d) ? payload.d : null);
}

export function historyLists(payload) {
  return ['htr', 'gr', 'history', 'histories', 'rounds', 'results', 'ls', 'lrs', 'h']
    .filter(key => Array.isArray(payload[key]))
    .map(key => ({ key, items: payload[key] }));
}

const faces = (...values) => values.map(Number).filter(v => Number.isFinite(v) && v > 0);

function taiXiu3(payload) {
  const dice = faces(payload.d1, payload.d2, payload.d3);
  if (dice.length !== 3) return null;
  const total = dice.reduce((a, b) => a + b, 0);
  return {
    dice,
    total,
    taiXiu: total >= 11 ? 'tai' : 'xiu',
    chanLe: total % 2 === 0 ? 'chan' : 'le',
    triple: dice[0] === dice[1] && dice[1] === dice[2],
    md5: payload.md5 ?? null,
  };
}

function taiXiu7(payload) {
  const dice = faces(payload.d1, payload.d2);
  if (dice.length !== 2) return null;
  const total = dice.reduce((a, b) => a + b, 0);
  return {
    dice,
    total,
    taiXiu: total > 7 ? 'tai' : total < 7 ? 'xiu' : 'hoa',
    chanLe: total % 2 === 0 ? 'chan' : 'le',
    md5: payload.md5 ?? null,
  };
}

function baccarat(payload) {
  const d = payload.dices;
  if (!d || typeof d !== 'object') return null;
  const player = faces(d.pd1, d.pd2, d.pd3);
  const banker = faces(d.bd1, d.bd2, d.bd3);
  if (!player.length || !banker.length) return null;
  const playerTotal = player.reduce((a, b) => a + b, 0) % 10;
  const bankerTotal = banker.reduce((a, b) => a + b, 0) % 10;
  return {
    player,
    banker,
    playerTotal,
    bankerTotal,
    winner: playerTotal > bankerTotal ? 'player' : bankerTotal > playerTotal ? 'banker' : 'tie',
    natural: playerTotal >= 8 || bankerTotal >= 8,
    md5: payload.md5 ?? null,
  };
}

export function resultSummary(game, payload) {
  if (!payload || typeof payload !== 'object') return null;
  if (game.adapter === 'c5live') {
    if (payload.result == null) return null;
    return {
      value: payload.result,
      state: payload.state ?? null,
      cards: payload.cards ?? null,
      playerCards: payload.playerCards ?? null,
      bankerCards: payload.bankerCards ?? null,
      multipliers: payload.multipliers ?? null,
      jackpot: payload.jackpot ?? null,
    };
  }
  if (game.adapter === 'sicbo') {
    const diceResult = payload.lastGameResults?.diceResult;
    const dices = Array.isArray(diceResult?.dices) ? diceResult.dices.map(Number).filter(Number.isFinite) : null;
    if (!dices?.length) return null;
    return {
      dice: dices,
      total: dices.reduce((sum, value) => sum + value, 0),
      score: diceResult.score == null ? null : Number(diceResult.score),
      type: diceResult.type == null ? null : Number(diceResult.type),
      keyR: payload.keyR ?? payload.keyResult?.keyR ?? null,
    };
  }
  if (game.adapter === 'volta') {
    if (payload.winner == null && payload.proof == null) return null;
    return { winner: payload.winner ?? null, proof: payload.proof ?? null };
  }
  const command = Number(payload.cmd);
  switch (command) {
    case 1003:
    case 1004:
      return taiXiu3(payload);
    case 2006:
      return taiXiu3(payload);
    case 3006: {
      const red = Number(payload.d1);
      if (!Number.isFinite(red)) return null;
      return { red, white: 4 - red, coins: 4, chanLe: red % 2 === 0 ? 'chan' : 'le' };
    }
    case 8006: {
      const numbers = Array.isArray(payload.dices) ? payload.dices.map(Number) : [];
      return numbers.length ? { numbers, count: numbers.length } : null;
    }
    case 9006: {
      // d1..d3 are BC mini eids (0=GOURD/bầu, 1=CRAB/cua, 2=SHRIMP/tôm,
      // 3=FISH/cá, 4=CHICKEN/gà, 5=DEER/nai) — the bundle compares them
      // directly to bs[].eid, so 0 is a real face, not "missing".
      const dice = [payload.d1, payload.d2, payload.d3].map(Number);
      if (dice.some(value => !Number.isInteger(value) || value < 0 || value > 5)) return null;
      return { dice, faces: dice.map(value => BAU_CUA_FACES[value]) };
    }
    case 11006:
      return taiXiu7(payload);
    case 12006: {
      const base = taiXiu7(payload);
      return base ? { ...base, miniSlot: Array.isArray(payload.mSS) ? payload.mSS : null } : null;
    }
    case 13006:
      return baccarat(payload);
    case 100007: {
      const multiplier = Number(payload.odd);
      if (!Number.isFinite(multiplier)) return null;
      return { multiplier, prize: payload.b ?? null, jackpot: payload.eI?.jp ?? null };
    }
    default:
      return null;
  }
}

export function normalize(game, frame, previousSessionId = null, at = new Date().toISOString()) {
  const payload = extractPayload(frame);
  if (!payload) return null;
  const id = sessionId(payload) ?? previousSessionId;
  const kind = classify(game, payload);
  return {
    game: game.key,
    gameId: payload.gid ?? game.gameId ?? null,
    sessionId: id,
    kind,
    command: payload.cmd ?? payload.command ?? payload.t ?? payload.type ?? null,
    result: kind === 'result' ? resultSummary(game, payload) : null,
    at,
    payload,
  };
}

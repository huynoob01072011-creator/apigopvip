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
export function sessionId(payload) { return payload.sessionId ?? payload.sid ?? payload.roundId ?? payload.round?.id ?? payload.eventId ?? payload.id ?? (typeof payload.d==='string'&&/^BC\d+$/.test(payload.d)?payload.d:null); }
export function historyLists(payload) {
  return ['htr','gr','history','histories','rounds','results','ls','lrs','h'].filter(key => Array.isArray(payload[key])).map(key => ({ key, items: payload[key] }));
}
export function normalize(game, frame, previousSessionId = null, at = new Date().toISOString()) {
  const payload = extractPayload(frame); if (!payload) return null;
  const id = sessionId(payload) ?? previousSessionId;
  return { game: game.key, gameId: payload.gid ?? game.gameId ?? null, sessionId: id, kind: classify(game,payload), command: payload.cmd ?? payload.command ?? payload.t ?? payload.type ?? null, at, payload };
}

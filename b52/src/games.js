// B52 registry. MiniGame games share one WS connection per zone and are
// routed by cmdRanges (payloads carry no gid). C5 games run on the
// streamingtp platform; Ktek games on the eno socket.io gateway.
const MINI = 'wss://minybordergs.weskb5gams.net/websocket';
const mini = (key, name, gameId, plugin, sub, snap, result, lo, hi) => ({
  key, name, gameId, adapter: 'ws', encoding: 'json', url: MINI, zone: 'MiniGame', plugin,
  subscriptions: [{ cmd: sub }],
  ...(plugin === 'aviatorPlugin' ? { subscriptions: [{ cmd: 100000, f: true }] } : {}),
  snapshotCommands: snap, resultCommands: result, historyCommands: [], cmdRanges: [[lo, hi]],
});
const c5 = (key, name, gameId, host, agent, table, openRequests = []) => ({
  key, name, gameId, adapter: 'c5live', providerHost: host, providerGameId: agent, tableId: table,
  openRequests, snapshotCommands: [100, 101], resultCommands: [104], historyCommands: [],
});
const ktek = (key, name, gameId, serviceId) => ({
  key, name, gameId, adapter: 'sicbo', serviceId, snapshotCommands: [], resultCommands: [],
});

export const games = [
  mini('tai-xiu', 'Tài Xỉu', 100, 'taixiuPlugin', 1005, [1005], [1003, 1004], 1000, 1099),
  mini('tai-xiu-md5', 'Tài Xỉu MD5', 101, 'taixiuKCBPlugin', 2000, [2000, 2005], [2006], 2000, 2099),
  mini('xoc-dia-mini', 'Xóc Đĩa Mini', 103, 'shakeDiskPlugin', 3000, [3000, 3005], [3006], 3000, 3099),
  mini('keno-mini', 'Keno Mini', 106, 'kenoPlugin', 8000, [8000, 8005], [8006], 8000, 8099),
  mini('bau-cua-mini', 'Bầu Cua Mini', 118, 'gourdCrabMiniPlugin', 9000, [9000, 9005], [9006], 9000, 9099),
  mini('tai-xiu-7', 'Tài Xỉu 7', 119, 'taixiuSevenPlugin', 11000, [11000, 11005], [11006], 11000, 11099),
  mini('tai-xiu-777', 'Tài Xỉu 777', 200, 'taixiuSevenMiniPlugin', 12000, [12000, 12005], [12006], 12000, 12099),
  mini('tai-xiu-baccarat', 'Tài Xỉu Baccarat', 117, 'taixiuBaccaratPlugin', 13000, [13000, 13005], [13006], 13000, 13099),
  mini('aviator', 'Aviator', 221, 'aviatorPlugin', 100000, [100000, 100005], [100007], 100000, 100099),
  c5('c5-rong-ho-live', 'Rồng Hổ Live (C5)', 314, 'dragon-api.streamingtp.com', 'dt_314', '314'),
  c5('c5-xoc-dia-live', 'Xóc Đĩa Live (C5)', 77786, 'xocdia-api.streamingtp.com', 'xd_77786', '77786', [{ code: 211, gameId: 'xd_77786', tableId: '77786' }]),
  c5('c5-xoc-dia-jackpot', 'Xóc Đĩa Jackpot (C5)', 77785, 'xocdia-api.streamingtp.com', 'xd_77785', '77785', [{ code: 211, gameId: 'xd_77785', tableId: '77785' }]),
  c5('c5-sicbo-live', 'Sicbo Live (C5)', 77783, 'sicbo-api.streamingtp.com', 'sb_77783', '77783', [{ code: 216, type: 'day', date: 'TODAY', gameId: 'sb_77783', tableId: '77783' }]),
  c5('c5-tai-xiu-jackpot', 'Tài Xỉu Jackpot (C5)', 77782, 'api.streamingtp.com', 'sb_77782', '77782'),
  c5('c5-bau-cua-live', 'Bầu Cua Live (C5)', 77784, 'baucua-api.streamingtp.com', 'bc_77784', '77784', [{ code: 211, gameId: 'bc_77784', tableId: '77784' }, { code: 216, type: 'day', date: 'TODAY', gameId: 'bc_77784', tableId: '77784' }]),
  c5('c5-baccarat-live', 'Baccarat Live (C5)', 77778, 'baccarat-api.streamingtp.com', 'bacca_77778', '77778', [{ code: 216, type: 'day', date: 'TODAY', gameId: 'bacca_77778', tableId: '77778' }]),
  c5('c5-baccarat-long-bao', 'Baccarat Long Bảo (C5)', 77779, 'api.streamingtp.com', 'bacca_77779', '77779', [{ code: 216, type: 'day', date: 'TODAY', gameId: 'bacca_77779', tableId: '77779' }]),
  ktek('sicbo-phuong-hoang', 'Sicbo Phượng Hoàng', 3996, '3996'),
  { key: 'the-thao', name: 'Thể Thao (K+)', gameId: 1004, adapter: 'sport', agentId: 13, snapshotCommands: [], resultCommands: [] },
  { key: 'volta-md5', name: 'Volta MD5', gameId: 22025, adapter: 'volta', agentId: 13, snapshotCommands: [], resultCommands: [] },
];

export function selectGames(keys = 'all') {
  const selected = String(keys).split(',').map(s => s.trim()).filter(Boolean)
    .flatMap(k => k === 'all' ? games : [games.find(g => g.key === k)]);
  if (selected.some(g => !g)) throw new Error('Unknown game key. Run npm run games.');
  return [...new Map(selected.map(g => [g.key, g])).values()];
}

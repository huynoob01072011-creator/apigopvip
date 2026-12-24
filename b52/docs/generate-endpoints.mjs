import { writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { games } from '../src/games.js';

const fields = ['key', 'name', 'gameId', 'adapter', 'url', 'zone', 'plugin', 'subscriptions',
  'snapshotCommands', 'resultCommands', 'cmdRanges', 'providerHost', 'providerGameId', 'tableId',
  'openRequests', 'serviceId', 'agentId'];

const document = {
  observedDate: new Date().toISOString().slice(0, 10),
  website: 'https://play.b52.promo/?app_id=B52',
  scope: 'Cau hinh B52 lay tu bundle frontend, lobby sau dang nhap that va frame thuc te cua tung ban. Khong ghi credential/token that vao docs.',
  authentication: [
    {
      method: 'POST',
      url: 'https://bfivegwlog.gwtenkges.com/user/login.aspx',
      contentType: 'application/json',
      body: '{"username","password","app_id":"b52.promo","os","device","browser","fg","version","aff_id"}',
      usage: 'Dang nhap HTTP thuan; token nam o data[0].token (35 ky tu) va duoc dung lam accessToken cho moi socket.',
    },
    {
      method: 'POST',
      url: 'https://api.wsmt8g.cc/v2/auth/token/login',
      contentType: 'application/x-www-form-urlencoded',
      body: 'token={accessToken}&device={os,platform,browser,browserVersion,language,ssid}',
      usage: 'Doi token B52 lay token provider eno cho C5 va Ktek (data.userId, data.token).',
    },
  ],
  providers: {
    'ws-minigame': {
      url: 'wss://minybordergs.weskb5gams.net/websocket',
      zone: 'MiniGame',
      login: '[1,"MiniGame","","",{"agentId":"1","accessToken":"<token>","reconnect":false}]',
      subscribe: '["6","MiniGame","<plugin>",{"cmd":<subscribe>}]',
      ping: '["7","MiniGame","1",<n>] moi 5 giay',
      payload: '[5,{...}]',
    },
    c5: {
      url: 'wss://<providerHost>/ws?token=<providerToken>&tableId=<table>&gameId=<agent>',
      frames: { 100: 'snapshot + history[]', 101: 'trang thai van', 104: 'ket qua', 211  : 'yeu cau lich su', 216: 'yeu cau lich su ngay' },
    },
    ktek: {
      url: 'wss://ws06.wsmt8g.cc/socket.io/?token=<providerToken>&sv=v5&env=portal&games=all&ssid=<ssid>&EIO=3&transport=websocket',
      services: { 3996: 'Sicbo Phuong Hoang' },
      note: 'Mot socket/provider token moi account; chi giu Sicbo vi Rong Ho 3989 va Super Baccarat 3992 chi day history/resultHistory, khong co ket qua tung van.',
    },
    sport: {
      setting: 'https://gali.sb21.net/setting?agentId=13',
      markets: '<feed>/event/get-event-market?lang=vi&agentId=13&days=2&isLive=true|false&sportId=1',
    },
    volta: {
      setting: 'https://gali.sb21.net/volta/setting?agentId=13',
      state: '<expose>/volta?lang=vi&agentId=13',
      history: '<expose>/volta/history?check-total=true&fromDate=<ISO>&index=0&matchType=4&size=30&timezoneOffset=-420',
    },
  },
  games: games.map(game => Object.fromEntries(fields.filter(field => game[field] !== undefined).map(field => [field, game[field]]))),
  httpApi: [
    { method: 'GET', path: '/health' },
    { method: 'GET', path: '/games' },
    { method: 'GET', path: '/games/:key' },
    { method: 'GET', path: '/games/:key/latest' },
    { method: 'GET', path: '/games/:key/snapshot' },
    { method: 'GET', path: '/games/:key/history?limit=100' },
    { method: 'GET', path: '/games/:key/results?limit=100' },
  ],
};

await writeFile(fileURLToPath(new URL('./endpoints.json', import.meta.url)), JSON.stringify(document, null, 2) + '\n');
console.log(`wrote ${document.games.length} games`);

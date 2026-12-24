import { parseArgs } from 'node:util';
import { Session } from './session.js';
import { browserLogin } from './browser-login.js';
import { games,selectGames } from './games.js';
import { Store } from './store.js';
import { GameSocket } from './ws-client.js';
import { ProviderClient } from './provider-client.js';
import { SicboClient as SicboNodeClient } from './sicbo-node-client.js';
import { C5LiveClient } from './c5live-client.js';
import { createApi } from './server.js';
import { redact } from './redact.js';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
export async function run({args=process.argv.slice(2),fixedGame=null,printEvents=false,defaultNoServer=false}={}) {
const {values,positionals}=parseArgs({args,allowPositionals:true,options:{games:{type:'string'},duration:{type:'string',default:'0'},port:{type:'string'},server:{type:'boolean'},'no-server':{type:'boolean'},stdout:{type:'boolean'},headed:{type:'boolean'},help:{type:'boolean'},'tu-linh-room':{type:'string',default:'con-muc'}}});
printEvents=printEvents||values.stdout;
const info=printEvents?console.error:console.log;
const command=positionals[0]||'collect';
if(values.help){
 console.log(fixedGame?`Game: ${selectGames(fixedGame)[0].name} (${fixedGame})\nnode ${process.argv[1]} [--duration seconds] [--server] [--port 3000] [--headed]\nDữ liệu JSONL ra stdout; thông báo ra stderr. Ctrl+C để dừng.`:'npm start -- [--games all|tai-xiu,volta,...] [--duration seconds] [--port 3000] [--no-server] [--stdout]\nnpm run login\nnpm run games\nLogin: trình duyệt (Playwright/Chromium)\n789club URL: C789_URL=https://play.789club.hamburg (doi mien 789club khi thay link)\nTrang login: C789_WEB_URL (mac dinh https://play.789club.hamburg/?affId=789)\nAPI URL: C789_API_ORIGIN=https://api.atpman.net (chi khi API login doi)\nTu Linh room: --tu-linh-room con-muc (789club chi co phong Con Muc/Squid)');return;
}
if(command==='games'){console.log(JSON.stringify((fixedGame?selectGames(fixedGame):games).map(({key,name,gameId,adapter})=>({key,name,gameId,adapter})),null,2));return;}
const file=process.env.C789_SESSION_FILE||'sessions/session.json';
const loginOptions={username:process.env.C789_USERNAME,password:process.env.C789_PASSWORD,file,headed:values.headed};
const clients=[];let session,server,store,stopping=false;
async function shutdown(){if(stopping)return;stopping=true;await session?.browser?.close();await Promise.all(clients.map(client=>client.stop()));if(server)await new Promise(r=>server.close(r));if(store)for(const state of store.games.values())store.status(state,'stopped');await store?.flush();}
try {
 if(command==='login'){session=await browserLogin(loginOptions);info('Session saved locally.');return;}
 if(command!=='collect')throw new Error('Unknown command. Use collect, login, or games.');
 const duration=Number(values.duration),port=Number(values.port||process.env.C789_PORT||3000);if(!Number.isFinite(duration)||duration<0)throw new Error('duration must be a non-negative number');if(!Number.isInteger(port)||port<0||port>65535)throw new Error('Invalid port');
 if(fixedGame&&values.games&&values.games!==fixedGame)throw new Error(`This file only reads ${fixedGame}. Run the file for the other game.`);
 const selected=selectGames(fixedGame||values.games||process.env.C789_GAMES||'all').map(g=>({...g}));
 const rooms={'con-muc':'SD_ConMucPlugin'};if(!rooms[values['tu-linh-room']])throw new Error('Unknown Tu Linh room (789club only has con-muc)');const tuLinh=selected.find(g=>g.key==='xoc-dia-tu-linh');if(tuLinh)tuLinh.plugin=rooms[values['tu-linh-room']];
 store=new Store({directory:process.env.C789_DATA_DIR||'data',onEvent:printEvents?event=>console.log(JSON.stringify(event)):null});await store.init(selected);
 const wantsSicbo=selected.some(g=>g.adapter==='sicbo');
 try{session=await Session.load(file);await session.refresh();}catch(error){if(!loginOptions.username||!loginOptions.password)throw error;session=await browserLogin(loginOptions);if(session.browser)await session.browser.close();}
 // Sicbo MD5 uses the Node provider client (xeuigogo service 3986) like
 // 789test: the browser reader proved unstable when other WS clients share
 // the same session (the page loses the Sicbo scene). The browser reader in
 // sicbo-client.js is kept for manual fallback but is no longer wired in.
 if(wantsSicbo)clients.push(new SicboNodeClient(selected.find(g=>g.adapter==='sicbo'),session,store));
 const groups=new Map();for(const game of selected.filter(g=>g.adapter==='ws')){const key=game.url+'|'+game.zone;if(!groups.has(key))groups.set(key,[]);groups.get(key).push(game);}
 for(const group of groups.values())clients.push(new GameSocket(group,session,store,{password:process.env.C789_PASSWORD||''}));
 for(const game of selected.filter(g=>['sport','volta','cockfight'].includes(g.adapter)))clients.push(new ProviderClient(game,session,store));
 for(const game of selected.filter(g=>g.adapter==='c5live'))clients.push(new C5LiveClient(game,session,store));
 if(!values['no-server']&&(!defaultNoServer||values.server||values.port!==undefined)){server=await createApi(store,{host:process.env.C789_HOST||'127.0.0.1',port});info(`API listening on http://${process.env.C789_HOST||'127.0.0.1'}:${server.address().port}`);}
 await Promise.all(clients.map(c=>c.start()));info(`Collecting ${selected.map(g=>g.name).join(', ')}. Data directory: ${store.directory}`);
 const monitor=setInterval(()=>info(JSON.stringify({at:new Date().toISOString(),games:store.list()})),15000);
 await new Promise(resolve=>{const done=()=>{clearInterval(monitor);resolve();};process.once('SIGINT',done);process.once('SIGTERM',done);if(duration>0){const timer=setTimeout(done,duration*1000);timer.unref();}});
 info(JSON.stringify({final:store.list()}));await shutdown();
}catch(error){console.error(String(redact(error.message)));await shutdown().catch(()=>{});process.exitCode=1;}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url))await run();

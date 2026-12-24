import test from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { mkdtemp,readFile,rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { encode } from '@msgpack/msgpack';
import { redact } from '../src/redact.js';
import { decodeFrame,GameSocket } from '../src/ws-client.js';
import { normalize } from '../src/normalize.js';
import { Store } from '../src/store.js';
import { games,selectGames } from '../src/games.js';
import { createApi } from '../src/server.js';
import { unwrapAuthentication } from '../src/http.js';
const game=games.find(g=>g.key==='tai-xiu');
test('MessagePack and JSON preserve real integer and result fields',()=>{
 const frame=[5,{cmd:1003,d1:6,d2:6,d3:1,gBB:905055499}];
 assert.deepEqual(decodeFrame(Buffer.from(encode(frame)),true),frame);
 assert.deepEqual(decodeFrame(Buffer.from(JSON.stringify(frame)),false),frame);
});
test('Redact credentials in positional login, serialized info, header, query and JWT',()=>{
 const raw=[1,'MiniGame','example-user','example-password',{info:JSON.stringify({wsToken:'ws-secret',refreshToken:'refresh-secret'}),signature:'signature-secret'}];
 const safe=JSON.stringify(redact({frame:raw,url:'wss://example.test/ws?token=query-secret&room=4',authorization:'auth-secret',jwt:'eyJhbGciOiJIUzI1NiJ9.abc.def'}));
 for(const secret of ['example-password','ws-secret','refresh-secret','signature-secret','query-secret','auth-secret','eyJhbGci'])assert(!safe.includes(secret));
 assert(safe.includes('room=4'));assert(safe.includes('example-user'));
});
test('Decode malformed binary explicitly fails rather than producing invented JSON',()=>assert.throws(()=>decodeFrame(Buffer.from([0xc1]),true)));
test('Results lacking sid use the preceding session ID',()=>{
 assert.equal(normalize(game,[5,{cmd:1003,d1:1,d2:2,d3:3}],3287088).sessionId,3287088);
 assert.equal(normalize(game,[5,{cmd:1002,sid:3287089}],3287088).sessionId,3287089);
});
test('Heartbeat and login acknowledgements are not game events',()=>{
 assert.equal(normalize(game,[6,7,0]),null);assert.equal(normalize(game,[1,true,0]),null);
});
test('Server authentication can be wrapped twice and must contain signed info',()=>{
 const auth={accessToken:'token',info:{username:'u'},signature:'s'};
 assert.equal(unwrapAuthentication({data:{data:auth}}),auth);assert.throws(()=>unwrapAuthentication({status:1}));
});
test('Unknown game identifiers fail early',()=>assert.throws(()=>selectGames('unknown-game')));
test('Bau Cua bet updates carry the real BC session ID without becoming results',()=>{
 const bc=games.find(g=>g.key==='bau-cua');const bet=normalize(bc,[5,{cmd:1103,d:'BC5006326',ets:[{eid:1,v:1000}]}]);
 assert.equal(bet.kind,'update');assert.equal(bet.sessionId,'BC5006326');
 const result=normalize(bc,[5,{cmd:1104,rt:{d1:2,d2:3,d3:3}}],bet.sessionId);assert.equal(result.kind,'result');assert.equal(result.sessionId,'BC5006326');
});
test('Sun Phung end markers attach only the final observed rate for the same session',async t=>{
 const directory=await mkdtemp(join(tmpdir(),'sunwin-phung-'));t.after(()=>rm(directory,{recursive:true,force:true}));
 const g=games.find(g=>g.key==='sun-phung');const store=new Store({directory});await store.init([g]);
 store.ingest(g,[5,{cmd:914,sid:7,aM:1.45}]);store.ingest(g,[5,{cmd:907,gid:506}]);
 assert.equal(store.state(g).results[0].payload.lastFlightRate,1.45);
 store.ingest(g,[5,{cmd:904,sid:8}]);store.ingest(g,[5,{cmd:907,gid:506}]);
 assert.equal(store.state(g).results[1].payload.lastFlightRate,null);await store.flush();
});
test('History persists, deduplicates identical server rounds and stores real dice results',async t=>{
 const directory=await mkdtemp(join(tmpdir(),'sunwin-test-'));t.after(()=>rm(directory,{recursive:true,force:true}));
 const store=new Store({directory,limit:3});await store.init([game]);
 store.ingest(game,[5,{cmd:1005,sid:31,htr:[{sessionId:29,resultRaw:123},{sessionId:30,resultRaw:456}]}]);
 store.ingest(game,[5,{cmd:1005,sid:31,htr:[{sessionId:30,resultRaw:456}]}]);
 store.ingest(game,[5,{cmd:1003,d1:2,d2:3,d3:6}]);store.ingest(game,[5,{cmd:1003,d1:2,d2:3,d3:6}]);
 await store.flush();const state=store.state(game);assert.equal(state.history.length,3);assert.equal(state.results.length,1);assert.equal(state.results[0].sessionId,31);assert.equal(state.results[0].payload.d3,6);
 const restored=new Store({directory,limit:3});await restored.init([game]);assert.equal(restored.state(game).results.length,1);
 const saved=JSON.parse(await readFile(join(directory,'tai-xiu.json'),'utf8'));assert.equal(saved.results[0].sessionId,31);
 store.status(game,'stopped');store.status(game,'stopped');assert.equal(store.state(game).lastRunningStatus,'streaming');await store.flush();
});
test('HTTP API exposes real snapshots/history and rejects mutations and invalid limits',async t=>{
 const directory=await mkdtemp(join(tmpdir(),'sunwin-api-'));t.after(()=>rm(directory,{recursive:true,force:true}));
 const store=new Store({directory});await store.init([game]);store.ingest(game,[5,{cmd:1005,sid:77}]);await store.flush();
 const server=await createApi(store,{port:0});t.after(()=>new Promise(r=>server.close(r)));const base='http://127.0.0.1:'+server.address().port;
 assert.equal((await (await fetch(base+'/games/tai-xiu/snapshot')).json()).data.sessionId,77);
 assert.equal((await fetch(base+'/games/tai-xiu/history?limit=-1')).status,400);
 assert.equal((await fetch(base+'/games',{method:'POST'})).status,405);
 assert.equal((await fetch(base+'/games/unknown')).status,404);
});
test('Shared XDTL connection subscribes once and routes two game IDs separately',async()=>{
 class FakeSocket extends EventEmitter{constructor(){super();this.readyState=1;this.frames=[];FakeSocket.instance=this;}send(data){this.frames.push(JSON.parse(data));}terminate(){this.readyState=3;}close(){this.emit('close');}}
 const a=games.find(g=>g.key==='xoc-dia-tu-linh'),b=games.find(g=>g.key==='bau-cua-loc-thu');const records=[];
 const store={status(){},ingest(g,f){records.push([g.key,f[1].gid]);return {kind:'snapshot'};}};
 const session={refresh:async()=>{},username:'u',wsToken:'ws',loginOptions:()=>({info:'signed',signature:'sig'})};
 const client=new GameSocket([a,b],session,store,{WebSocketClass:FakeSocket,reconnect:false});await client.start();const socket=FakeSocket.instance;socket.emit('open');socket.emit('message',Buffer.from('[1,true,0]'),false);
 assert.equal(socket.frames.filter(f=>f[0]===6).length,2);
 socket.emit('message',Buffer.from('[5,{"gid":14,"cmd":202}]'),false);socket.emit('message',Buffer.from('[5,{"gid":16,"cmd":202}]'),false);
 assert.deepEqual(records,[['xoc-dia-tu-linh',14],['bau-cua-loc-thu',16]]);client.stop();
});
test('Rejected socket token force-refreshes the session once before reconnecting',async()=>{
 class FakeSocket extends EventEmitter{constructor(){super();this.readyState=1;this.closed=false;FakeSocket.instance=this;}send(){}terminate(){}close(){this.closed=true;this.emit('close');}}
 const refreshes=[];
 const session={refresh:async(options)=>{refreshes.push(options);},username:'u',wsToken:'ws',loginOptions:()=>({info:'signed',signature:'sig'})};
 const client=new GameSocket(game,session,{status(){},ingest(){}},{WebSocketClass:FakeSocket,reconnect:false});await client.start();const socket=FakeSocket.instance;socket.emit('open');
 socket.emit('message',Buffer.from('[1,false,107,"","MiniGame","invalid"]'),false);
 await new Promise(resolve=>setTimeout(resolve,50));
 assert.deepEqual(refreshes.filter(o=>o?.force),[{force:true}]);assert.equal(socket.closed,true);client.stop();
});
test('C5 live events parse snapshot/history/result, strip account fields, and reuse round numbers',async()=>{
 const {c5Events,C5LiveClient}=await import('../src/c5live-client.js');
 const g=games.find(x=>x.key==='c5-baccarat-live');assert(g);
 const map=new Map();
 const snap=c5Events({code:100,roundNumber:10,roundId:'77778-1',state:'betting',user:'someone',user_uuid:'u1',history:[{roundId:'77778-0',roundNumber:9,result:'1-0-a-b'}]},map);
 assert.equal(snap[0].kind,'snapshot');assert.equal(snap[1].kind,'result');assert.equal(snap[1].payload.sessionId,9);assert(!('user' in snap[0].payload.raw));
 const res101=c5Events({code:101,roundNumber:10,roundId:'77778-1',state:'showResults',result:'2-0-x-y',cards:{P:[],B:[]}},map);
 assert(res101.some(e=>e.kind==='result'&&e.payload.command===104));
 const res104=c5Events({code:104,roundId:'77778-1',result:'2-0-x-y'},map);
 assert.equal(res104[0].payload.sessionId,10);
 assert.deepEqual(c5Events({code:109,winners:[]},map),[]);
 class FakeSocket extends EventEmitter{constructor(url,options){super();this.url=url;this.options=options;this.readyState=1;this.sent=[];FakeSocket.instance=this;}send(d){this.sent.push(JSON.parse(d));}terminate(){}close(){this.emit('close');}}
 const records=[];const store={status(){},ingest(game,payload,source,kind){records.push([source,kind,payload.sessionId,payload.result]);return {};}};
 const client=new C5LiveClient(g,{},store,{WebSocketClass:FakeSocket,reconnect:false,origin:'https://web.sunwin.republican'});
 await client.start();const sock=FakeSocket.instance;sock.emit('open');
 assert.equal(sock.sent.length,(g.openRequests||[]).length);if(sock.sent[0]){assert.equal(sock.sent[0].code,216);assert.match(sock.sent[0].date,/^\d{4}-\d{2}-\d{2}$/);}
 sock.emit('message',Buffer.from(JSON.stringify({code:104,roundId:'77778-9',result:'x'})),false);
 assert(records.some(r=>r[1]==='result'&&r[3]==='x'));client.stop();
});


import { isSicboResult } from '../src/sicbo-client.js';
test('Sicbo recognizes both numeric and decoded string state codes, never betting state',()=>{
 for(const state of [3,4,'3','4'])assert.equal(isSicboResult({state,lastGameResults:{diceResult:{dices:[1,4,2]}}}),true);
 assert.equal(isSicboResult({state:'1',lastGameResults:{diceResult:{dices:[1,4,2]}}}),false);
 assert.equal(isSicboResult({state:'3',lastGameResults:null}),false);
});

import { Session } from '../src/session.js';
import { ProviderClient, decodeProviderFrame, decodeProviderResponse, voltaEvents, cockfightSession, cockfightHistory } from '../src/provider-client.js';
test('Provider history decodes its nested JSON response and rejects empty success bodies',()=>{
 assert.deepEqual(decodeProviderResponse('{"0":1,"1":[{"10":99}]}'),{'0':1,'1':[{'10':99}]});
 assert.throws(()=>decodeProviderResponse(''));
});
test('Volta current stream recognizes published winners and keeps unresolved rounds as snapshots',()=>{
 const events=voltaEvents({t:'current',d:[{'0':2008,'2':[{'8':10,'2':'Home','3':'Away','25':2,'29':'public-md5','30':'published-reveal'},{'8':11,'2':'Home','3':'Away'}]}]});
 assert.equal(events[0].sessionId,10);assert.equal(events[0].winner,'Away');assert.equal(events[0].reveal,'published-reveal');assert.equal(events[1].winner,null);
});
test('Volta sends the required token header on current and historical requests',async()=>{
 const calls=[],records=[];
 const request=async(url,options)=>{calls.push({url,options});return url.includes('/history?')?JSON.stringify({'0':1,'1':[{'10':99,'11':'sun','13':'revealed-proof'}]}):{events:[]};};
 const store={ingest(...args){records.push(args);},status(){assert.fail('Authenticated provider request unexpectedly failed');}};
 const client=new ProviderClient(games.find(g=>g.key==='volta'),{},store,{request});
 client.meta={api:'https://example.test',token:'provider-token',obtainedAt:Date.now()};await client.tick();
 assert.equal(calls.length,2);for(const call of calls)assert.equal(call.options.headers.token,'provider-token');
 assert.equal(records.at(-1)[1].sessionId,99);assert.equal(records.at(-1)[3],'result');
});
test('Cockfight decodes nested JSON and keeps actual session IDs and winner-only statistics',()=>{
 const wire=JSON.stringify(JSON.stringify([0,1,0,{'3':82805,'7':'settled','11':'Wala'}]));
 const decoded=decodeProviderFrame(Buffer.from(wire));const session=cockfightSession(decoded[3]);
 assert.equal(session.sessionId,82805);assert.equal(session.winner,'Wala');assert.equal(session.status,'settled');
 const history=cockfightHistory({'0':[{'0':'Meron','1':0},{'0':'Wala','1':1}]});
 assert.deepEqual(history.history,[{winner:'Meron',index:0},{winner:'Wala',index:1}]);
 assert.equal(history.history[0].sessionId,undefined);
});
test('Expired access token renews with refresh token then obtains signed socket credentials',async()=>{
 const old={accessToken:'old-token',refreshToken:'refresh-token',info:{username:'u'},signature:'old-signature',expireIn:0};
 const fresh={accessToken:'fresh-token',refreshToken:'fresh-refresh',info:{username:'u',wsToken:'fresh-ws'},signature:'fresh-signature',expireIn:Date.now()+1200000};
 const calls=[];const request=async(url,options)=>{
  calls.push([url,options]);if(calls.length===1)return{status:500};if(calls.length===2)return{status:0,data:{accessToken:'renewed-access'}};return{status:0,data:fresh};
 };
 const session=new Session(old,{request});await session.refresh();assert.equal(session.token,'fresh-token');assert.equal(session.wsToken,'fresh-ws');assert.equal(calls.length,3);
 assert.equal(new URL(calls[1][0]).searchParams.get('command'),'refreshToken');assert.equal(calls[2][1].token,'renewed-access');
});

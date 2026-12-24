import WebSocket from 'ws';
import { HttpsProxyAgent } from 'https-proxy-agent';
import { getJson } from './http.js';
import { redact } from './redact.js';
const withToken=(url,token)=>{const u=new URL(url);u.searchParams.set('token',token);return u.href;};
export function decodeProviderFrame(data) {
 let value=JSON.parse(data.toString());
 if(typeof value==='string')value=JSON.parse(value);
 return value;
}
export function decodeProviderResponse(value) {
 if(typeof value==='string'){
  if(!value)throw new Error('Provider returned an empty response');
  value=JSON.parse(value);
 }
 if(!value||typeof value!=='object')throw new Error('Provider response is not game data');
 return value;
}
export function voltaEvents(value) {
 if(value?.t!=='current')return [];
 const leagues=typeof value.d==='string'?JSON.parse(value.d):value.d;
 if(!Array.isArray(leagues))return [];
 return leagues.flatMap(league=>(league['2']||[]).map(row=>({sessionId:row['8']??null,home:row['2'],away:row['3'],winnerCode:row['25']||0,winner:row['25']===1?row['2']:row['25']===2?row['3']:null,md5:row['29'],reveal:row['30'],finish:row['28'],raw:row})));
}
export function cockfightSession(data) {
 return {sessionId:data['3']??null,status:data['7'],winner:data['11']||null,raw:data};
}
export function cockfightHistory(statistics) {
 return {statistics,history:(statistics['0']||[]).map(row=>({winner:row['0'],index:row['1']}))};
}
export class ProviderClient {
 constructor(game,session,store,{pollMs=10000,request=getJson}={}){Object.assign(this,{game,session,store,pollMs,request});this.stopped=false;this.meta=null;this.timer=null;this.socket=null;this.pingTimer=null;this.polls=0;this.ticking=false;}
 async start(){this.stopped=false;await this.tick();if(!this.stopped)this.timer=setInterval(()=>this.tick(),this.pollMs);}
 async setup(){
  await this.session.refresh();
  const tokenResponse=await getJson('https://sport.azhkthg1.com/?command=get-token',{token:this.session.token});
  const token=tokenResponse.data?.token;if(!token)throw new Error('Provider token unavailable');
  this.meta={token,obtainedAt:Date.now()};
  if(this.game.adapter==='sport'){
   const settings=await getJson('https://gali.sb21.net/setting?agentId=32');
   this.meta.api=settings.domains.urlHomeExposeService;
   this.openFeed(withToken(`${settings.domains.urlHomeWebsocket}/ws?clientId=sun`,token),['SUB:s:1']);
  }else if(this.game.adapter==='volta'){
   const settings=await getJson('https://gali.sb21.net/volta/setting?agentId=32');
   this.meta.api=settings.domains.expose;
   await getJson(withToken(this.meta.api+'/user/getUserByToken',token));
   this.openFeed(withToken(settings.domains.socket+'/',token));
  }else if(this.game.adapter==='voltas'){
   this.meta.api='https://volui.sb21.net/volta-be-ui';
   const headers={token};const settings=await getJson(this.meta.api+'/agents/123/settings',{headers});
   const user=await getJson(withToken(this.meta.api+'/user',token));
   this.meta.playerId=user['5'];const socket=settings['4']?.[0];if(socket){const url=new URL(withToken(socket+'/',token));url.searchParams.set('playerId',this.meta.playerId);this.openFeed(url.href);}
  }else if(this.game.adapter==='cockfight'){
   this.meta.api='https://cofibeui.sportb2.com/cf-be';
   const user=await getJson(withToken(this.meta.api+'/user?agentId=32',token),{headers:{token,lng:'vi'}});
   this.meta.playerId=user['5'];if(this.meta.playerId)this.openFeed('wss://cofi-ws.sportb2.com/?playerId='+encodeURIComponent(this.meta.playerId));
  }else throw new Error('Unsupported provider adapter');
 }
 openFeed(url,subscriptions=[]){
  this.socket?.terminate();if(this.pingTimer)clearInterval(this.pingTimer);
  const proxy=process.env.HTTPS_PROXY||process.env.HTTP_PROXY;
  const socket=this.socket=new WebSocket(url,{...(proxy?{agent:new HttpsProxyAgent(proxy)}:{}),origin:'https://web.sunwin.review',handshakeTimeout:20000,maxPayload:20*1024*1024});
  let ping=0;
  socket.on('open',()=>{for(const item of subscriptions)socket.send(item);if(['volta','cockfight'].includes(this.game.adapter))this.pingTimer=setInterval(()=>{if(socket.readyState===WebSocket.OPEN)socket.send('ping_'+(++ping));},5000);});
  socket.on('message',data=>{
   try{
    const value=decodeProviderFrame(data);if(value?.pong!==undefined)return;
    if(this.game.adapter==='sport'){
     if(['event_up','event_ins','event_rm'].includes(value.t)){const payload={...value.d,eventType:value.t};this.store.ingest(this.game,payload,'wss',/END|FINISH|CLOSED/i.test(payload.status||'')?'result':'update');}
    }else if(this.game.adapter==='volta'){
     for(const payload of voltaEvents(value))this.store.ingest(this.game,payload,'wss',payload.winner?'result':'snapshot');
    }else if(this.game.adapter==='cockfight'){
     if(value[1]===1){const payload=cockfightSession(value[3]);this.store.ingest(this.game,payload,'wss',payload.status==='settled'&&payload.winner?'result':'snapshot');}
     else if(value[1]===3)this.store.ingest(this.game,cockfightHistory(value[3]),'wss','history');
    }else this.store.ingest(this.game,value,'wss');
   }catch{ /* Unknown binary formats are not reported as decoded game data. */ }
  });
  socket.on('error',()=>{ /* HTTPS polling remains active; transport status is exposed in snapshots. */ });
 }
 async tick(){
  if(this.stopped||this.ticking)return;this.ticking=true;
  try{
   if(!this.meta||Date.now()-this.meta.obtainedAt>10*60*1000||this.socket?.readyState===WebSocket.CLOSED)await this.setup();
   const {api,token}=this.meta;
   if(this.game.adapter==='sport'){
    for(const isLive of [true,false]){
     const data=await getJson(withToken(`${api}/event/get-event-market?agentId=32&days=2&isLive=${isLive}&sportId=1`,token));
     this.store.ingest(this.game,{isLive,data,providerSocketConnected:this.socket?.readyState===WebSocket.OPEN},'https','snapshot');
    }
   }else if(this.game.adapter==='volta'){
    const headers={token};const data=decodeProviderResponse(await this.request(withToken(`${api}/volta?agentId=1&days=1&isLive=true`,token),{headers}));
    this.store.ingest(this.game,{data,providerSocketConnected:this.socket?.readyState===WebSocket.OPEN},'https','snapshot');
    if(this.polls%3===0){
     const date=encodeURIComponent(new Date().toISOString());const history=decodeProviderResponse(await this.request(`${api}/volta/history?fromDate=${date}&timezoneOffset=-420&matchType=4&size=20`,{headers}));
     this.store.ingest(this.game,{history:history['1']||[],total:history['0']},'https-history','history');
     for(const row of history['1']||[])this.store.ingest(this.game,{sessionId:row['10'],winner:row['11'],proof:row['13'],raw:row,command:'historical-result'},'https-history','result');
    }
   }else if(this.game.adapter==='voltas'){
    const headers={token};const data=await getJson(`${api}/events`,{headers});
    for(const row of data)this.store.ingest(this.game,{sessionId:row['8'],status:row['34'],raw:row,providerSocketConnected:this.socket?.readyState===WebSocket.OPEN},'https',/END|FINISH/i.test(row['34']||'')?'result':'snapshot');
    if(this.polls%3===0){const statistics=await getJson(`${api}/statistics`,{headers});this.store.ingest(this.game,{statistics,history:statistics.winTeams||[]},'https-history','history');}
   }else if(this.game.adapter==='cockfight'){
    const data=await this.request(`${api}/session`,{headers:{token,lng:'vi'}}),payload=cockfightSession(data);this.store.ingest(this.game,payload,'https',payload.status==='settled'&&payload.winner?'result':'snapshot');
    if(this.polls%3===0){const statistics=await this.request(`${api}/session/statistic`,{headers:{token,lng:'vi'}});this.store.ingest(this.game,cockfightHistory(statistics),'https-history','history');}
   }
   this.polls++;
  }catch(error){this.store.status(this.game,'error',redact(error.message));this.meta=null;}
  finally{this.ticking=false;}
 }
 async stop(){this.stopped=true;clearInterval(this.timer);clearInterval(this.pingTimer);this.socket?.terminate();while(this.ticking)await new Promise(r=>setTimeout(r,25));this.store.status(this.game,'stopped');}
}

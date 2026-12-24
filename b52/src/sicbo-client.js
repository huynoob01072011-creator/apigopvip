import WebSocket from 'ws';
import { randomBytes } from 'node:crypto';
import { HttpsProxyAgent } from 'https-proxy-agent';
import { postForm } from './http.js';
import { redact } from './redact.js';
import { b52Origin } from './b52-url.js';

const USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36';
// B52 Ktek live-dealer tables (only Sicbo Phượng Hoàng 3996 is collected;
// Rồng Hổ 3989 and Baccarat 3992 only push history) run on the eno
// socket.io gateway of this brand. The gateway names its join snapshot
// client-join-game-result and table updates state-updated; Sunwin/789club
// event names are aliases too.
const DEFAULT_API = 'https://api.wsmt8g.cc';
const DEFAULT_SOCKET = 'wss://ws06.wsmt8g.cc/socket.io/';
const DEFAULT_SERVICE_ID = '3996';

export function isSicboResult(snapshot){return [3,4].includes(Number(snapshot.state))&&!!snapshot.lastGameResults?.diceResult;}

function diceResult(value){
 if(typeof value!=='string')return null;
 const [faces,score,type]=value.split(':');
 const dices=faces.split(',').filter(Boolean);
 return dices.length===3?{dices,score:score??null,type:type??null}:null;
}
function historyList(value){return typeof value==='string'?value.split(',').filter(Boolean):[];}
function stateCode(cs){const state=Number(String(cs||'').split(':')[0]);return Number.isFinite(state)?String(state):null;}
function keyResult(payload){return payload?.keyR?{key:payload.key??null,keyS:payload.keyS??null,keyR:payload.keyR}:null;}
function socketUrl(base,token,ssid){
 const url=new URL(base);
 for(const [key,value] of Object.entries({token,sv:'v5',env:'portal',games:'all',ssid,EIO:'3',transport:'websocket',t:randomBytes(4).toString('base64').replace(/[^a-zA-Z0-9]/g,'').slice(0,7)}))url.searchParams.set(key,value);
 return url.href;
}

export class SicboClient {
 constructor(game,session,store,{api=process.env.B52_SICBO_API||DEFAULT_API,socket=process.env.B52_SICBO_WS||DEFAULT_SOCKET,origin=process.env.B52_SICBO_ORIGIN||b52Origin(),reconnectDelayMs=5000,heartbeatMs=10000,debug=process.env.B52_SICBO_DEBUG==='1',login=postForm,WebSocketClass=WebSocket}={}){Object.assign(this,{game,session,store,api,socket,origin,reconnectDelayMs,heartbeatMs,debug,login,WebSocketClass});this.serviceId=game.serviceId||process.env.B52_SICBO_SERVICE_ID||DEFAULT_SERVICE_ID;this.stopped=false;this.socketClient=null;this.reconnectTimer=null;this.heartbeatTimer=null;this.retryTimer=null;this.startupTimer=null;this.tableTimer=null;this.keyAB=null;this.userId=null;this.ssid=null;this.tableId=process.env.B52_SICBO_TABLE||null;this.q52=1;this.lastNamespace='';this.joined=false;this.startupSent=false;this.signature=null;this.sessionId=null;this.md5=null;this.resultHistory=[];this.resultSessions=new Set();this.pendingReveal=null;this.generation=0;}
 async start(){
  this.stopped=false;this.store.status(this.game,'connecting');await this.connect();
 }
 async connect(){
  if(this.stopped)return;const generation=++this.generation;this.clearConnection();this.store.status(this.game,'connecting');
  try{
   const auth=await this.providerLogin();if(this.stopped||generation!==this.generation)return;
   this.userId=auth.userId;this.open(auth.token,generation);
  }catch(error){if(this.stopped||generation!==this.generation)return;this.store.status(this.game,'error',redact(error.message));this.scheduleReconnect();}
 }
 async providerLogin(){
  await this.session.refresh();
  const token=this.session.token;if(!token)throw new Error('Missing access token; run npm run login.');
  this.ssid||=randomBytes(16).toString('hex');
  const device=JSON.stringify({os:'Windows',osVersion:'',platform:'DESKTOP_BROWSER',browser:'chrome',browserVersion:process.env.B52_BROWSER_VERSION||'158.0.0.0',language:'en',ssid:this.ssid});
  const response=await this.login(`${this.api}/v2/auth/token/login`,{token,device},{headers:{referer:`${this.origin}/`,'user-agent':USER_AGENT}});
  if(!response?.data?.userId){const code=response?.errors?.[0];throw new Error(`Provider login rejected${code?` (${code})`:''}. Run npm run login and retry.`);}
  return {userId:response.data.userId,token:response.data.token||token};
 }
 open(token,generation){
  const proxy=process.env.HTTPS_PROXY||process.env.HTTP_PROXY;
  const client=this.socketClient=new this.WebSocketClass(socketUrl(this.socket,token,this.ssid),{...(proxy?{agent:new HttpsProxyAgent(proxy)}:{}),origin:this.origin,handshakeTimeout:20000,maxPayload:20*1024*1024});
  this.token=token;this.keyAB=null;this.lastNamespace='';this.joined=false;this.startupSent=false;this.pendingReveal=null;
  client.on('open',()=>{if(this.stopped||generation!==this.generation)return;this.log('socket open');this.store.status(this.game,'authenticating');});
  client.on('unexpected-response',(request,response)=>this.store.status(this.game,'error',`Provider socket HTTP ${response.statusCode}`));
  client.on('error',error=>{if(!this.stopped&&generation===this.generation)this.store.status(this.game,'error',redact(error.message));});
  client.on('close',()=>{if(this.stopped||generation!==this.generation)return;this.store.status(this.game,'disconnected');this.scheduleReconnect();});
  client.on('message',(data,binary)=>{if(this.stopped||generation!==this.generation)return;try{this.onMessage(data,binary);}catch(error){this.store.status(this.game,'decode_error',redact(error.message));}});
  this.heartbeatTimer=setInterval(()=>{if(client.readyState===WebSocket.OPEN)client.send('2');},this.heartbeatMs);
 }
 onMessage(data,binary){
  const buffer=Buffer.isBuffer(data)?data:Buffer.from(data);
  if(binary)return this.onBinary(buffer);
  const text=buffer.toString('utf8');
  if(text==='2'){this.socketClient?.send('3');return;}
  if(text==='3')return;
  if(text.startsWith('0'))return this.onHandshake(text);
  if(text==='40')return;
  if(text.startsWith('40/p-'))return;
  if(/^45\d+-/.test(text))return this.onBinaryHeader(text);
  if(text.startsWith('42'))return this.onTextEvent(text);
 }
 onHandshake(text){
  try{
   const handshake=JSON.parse(text.slice(1));if(!handshake?.sid)return;
   this.keyAB=handshake.sid.substring(9,13);this.log('handshake',handshake.sid,this.keyAB);
  }catch{}
 }
 onBinaryHeader(text){
  const match=/^45\d+-(?:\d+-)?(\/p-[^,]+)/.exec(text);
  this.lastNamespace=match?match[1]:'';
 }
 onTextEvent(text){
  if(!text.startsWith('42['))return;
  let event;try{event=JSON.parse(text.slice(2));}catch{return;}
  if(event?.[0]==='socket-info'&&event[1]?.sId){this.keyAB=String(event[1].sId).substring(9,13);this.log('socket-info');this.startup();}
 }
 startup(){
  if(this.startupSent)return;this.startupSent=true;
  this.sendQ52();
  this.startupTimer=setTimeout(()=>{this.sendEnvelope('client-state-request',{serviceId:'wallet-service-id',objectId:this.userId,stateType:'wallet-type',token:this.token,commandId:randomBytes(16).toString('hex')});},100);
  this.retryTimer=setTimeout(()=>this.joinGame(),800);
 }
 joinGame(){
  if(this.stopped||this.joined||!this.keyAB)return;
  this.sendQ52();
  this.sendEnvelope('client-join-game-request',{serviceId:this.serviceId,token:this.token,env:0,lang:'vi',commandId:randomBytes(16).toString('hex')});
  clearTimeout(this.tableTimer);
  this.tableTimer=setTimeout(()=>{if(!this.joined&&!this.stopped)this.joinGame();},5000);
 }
 joinTable(){
  if(this.joined||!this.keyAB||!this.tableId)return;
  this.joined=true;clearTimeout(this.tableTimer);
  this.sendQ52();
  this.socketClient?.send(`40/p-${this.tableId}?token=${this.token}&sv=v5,`);
  this.socketClient?.send(`40/p-${this.serviceId}-notify?token=${this.token}&sv=v5,`);
  this.store.status(this.game,'joined');
 }
 onBinary(buffer){
  if(buffer.length<2)return;
  const game=new RegExp('^/p-' + this.serviceId).test(this.lastNamespace);
  const decoded=game?this.decode(buffer,true)??this.decode(buffer,false):this.decode(buffer,false)??this.decode(buffer,true);
  if(!decoded){this.store.status(this.game,'decode_error','Unable to decode provider frame');return;}
  const event=decoded.da?.ev;const payload=decoded.da?.da;
  if(event==='nlr')return this.onSnapshot('nlr',payload);
  // xeuigogo gateway (789club) names the join snapshot differently from the
  // Sunwin gateway; the payload shape is the same nlr table snapshot.
  if(event==='client-join-game-no-lobby-result')return this.onSnapshot('nlr',payload);
  if(event==='client-join-game-result')return this.onSnapshot('nlr',payload);
  if(event==='tsu')return this.onSnapshot('tsu',payload);
  if(event==='pse')return this.onReveal(payload);
  // xeuigogo gateway (789club) names: table-state-updated == tsu (and carries
  // the dice reveal dr/key/keyR when cs enters state 3/4, like pse);
  // table-betting-result / player-finish-event / wallet-updated are
  // per-player or bet-distribution noise for an observer collector.
  if(event==='table-state-updated'){this.onSnapshot('tsu',payload);if(payload?.dr)this.onReveal(payload);return;}
  // B52 Ktek gateway: state-updated wraps the table in {data:{...}} and a
  // reveal dr may sit on the unwrapped table when cs is 3/4.
  if(event==='state-updated'){const t=this.unwrapTable(payload);this.onSnapshot('tsu',payload);if(t?.dr)this.onReveal(t);return;}
 }
 unwrapTable(payload){
   if(!payload||typeof payload!=='object')return payload;
   if(payload.gn!==undefined||payload.cs!==undefined)return payload;
   const cand=Object.values(payload).find(v=>v&&typeof v==='object'&&!Array.isArray(v));
   const inner=cand?.data&&typeof cand.data==='object'?cand.data:cand;
   return inner&&typeof inner==='object'&&(inner.gn!==undefined||inner.cs!==undefined)?inner:payload;
  }
  decode(buffer,game){
  if(!game&&!this.keyAB)return null;
  const out=Buffer.alloc(buffer.length-1);
  for(let i=1;i<buffer.length;i++)out[i-1]=game?(buffer[i]-1+256)&255:(buffer[i]^this.keyAB.charCodeAt((i-1)%this.keyAB.length));
  try{const value=JSON.parse(out.toString('utf8'));return value?.da?.ev?value:null;}catch{return null;}
 }
 snapshotFrom(table,command){
  if(!table||typeof table!=='object')return null;
  const sessionId=table.gn??table.sessionId??this.sessionId;
  if(table.gn)this.sessionId=table.gn;
  if(table.md5)this.md5=table.md5;
  if(typeof table.rh==='string')this.resultHistory=historyList(table.rh);
  const state=stateCode(table.cs);
  const lastGameResults=table.lhr&&[3,4].includes(Number(state))?{diceResult:diceResult(table.lhr)}:null;
  const payload={state,sessionId,md5:table.md5??this.md5,keyResult:null,lastGameResults,resultHistory:this.resultHistory.join(','),history:this.resultHistory,command,tableId:this.tableId};
  const signature=JSON.stringify(payload);
  if(signature===this.signature)return null;
  this.signature=signature;return payload;
 }
 onSnapshot(command,payload){
  if(!payload||typeof payload!=='object')return;
  const userInfo=payload.userInfo;
  const tableId=userInfo?.tableId||payload.extendData?.tableId||Object.keys(payload).find(key=>/^\d{6,}$/.test(key))||this.tableId;
  if(tableId)this.tableId=String(tableId);
  const foundTable=payload[this.tableId]||payload[this.userId]||Object.values(payload).find(v=>v&&typeof v==='object'&&!Array.isArray(v)&&(v.gn!==undefined||v.cs!==undefined||v.tbId!==undefined))||payload;
  const table=(foundTable&&typeof foundTable==='object'&&foundTable.data&&typeof foundTable.data==='object'&&(foundTable.data.gn!==undefined||foundTable.data.cs!==undefined))?foundTable.data:foundTable;
  if(command==='nlr'&&!this.joined)this.joinTable();
  const snapshot=this.snapshotFrom(table,command);
  this.log(command,'table',this.tableId,'gn',table.gn,'state',stateCode(table.cs),'md5',table.md5?'yes':'no');
  if(this.pendingReveal){
   const pending=this.pendingReveal;const state=Number(stateCode(table.cs));
   if(snapshot?.sessionId&&[3,4].includes(state)&&pending.dr===table.lhr){this.pendingReveal=null;this.log('attaching buffered reveal',pending.dr,snapshot.sessionId);this.onReveal(pending);}
   else if(state===0||state===1){this.pendingReveal=null;this.log('dropping unmatched reveal',pending.dr);}
  }
  if(!snapshot)return;
  const reveal=command!=='pse'&&[3,4].includes(Number(stateCode(table.cs)))&&!!snapshot.lastGameResults?.diceResult;
  if(reveal&&(!snapshot.sessionId||!this.resultSessions.has(snapshot.sessionId))){
   if(snapshot.sessionId)this.resultSessions.add(snapshot.sessionId);
   this.store.ingest(this.game,{...snapshot,event:command,command:'result'},'provider-decoded','result');
   return;
  }
  this.store.ingest(this.game,snapshot,'provider-decoded','snapshot');
 }
 onReveal(payload){
  if(!payload||typeof payload!=='object')return;
  const state=stateCode(payload.cs)??'3';
  const result=diceResult(payload.dr);
  if(!result)return;
  if(!this.sessionId){this.pendingReveal=payload;this.log('reveal without session, buffering',payload.dr);return;}
  this.pendingReveal=null;
  const sessionId=this.sessionId;const signature=`${sessionId}:${payload.cs}:${payload.dr}`;
  if(signature===this.signature)return;this.signature=signature;
  this.log('reveal',sessionId,payload.dr,payload.keyR);
  if(sessionId)this.resultSessions.add(sessionId);
  const snapshot={state,sessionId,md5:this.md5,keyResult:keyResult(payload),lastGameResults:{diceResult:result},resultHistory:this.resultHistory.join(','),history:this.resultHistory,event:'pse',command:'result',tableId:this.tableId,key:payload.key??null,keyS:payload.keyS??null,keyR:payload.keyR??null,gwr:payload.gwr??null};
  this.store.ingest(this.game,snapshot,'provider-decoded','result');
 }
 sendEnvelope(event,payload){
  if(!this.keyAB||this.socketClient?.readyState!==WebSocket.OPEN)return;
  const object={id:randomBytes(16).toString('hex'),da:{ev:event,da:payload,v:1}};
  const json=Buffer.from(JSON.stringify(object),'utf8');
  const frame=Buffer.alloc(json.length+1);frame[0]=4;
  for(let i=0;i<json.length;i++)frame[i+1]=json[i]^this.keyAB.charCodeAt(i%this.keyAB.length);
  this.socketClient.send(frame);
 }
 sendQ52(){
  const client=this.socketClient;if(client?.readyState!==WebSocket.OPEN)return;
  client.send(`451-${this.q52++}["q52",{"p":1,"n":0}]`);
 }
 log(...args){if(this.debug)console.error('[sicbo]',...args);}
 scheduleReconnect(){
  if(this.stopped||this.reconnectTimer)return;
  this.reconnectTimer=setTimeout(()=>{this.reconnectTimer=null;this.connect();},this.reconnectDelayMs);
 }
 clearConnection(){
  clearInterval(this.heartbeatTimer);clearTimeout(this.startupTimer);clearTimeout(this.retryTimer);clearTimeout(this.tableTimer);
  this.heartbeatTimer=this.startupTimer=this.retryTimer=this.tableTimer=null;
  const client=this.socketClient;this.socketClient=null;
  if(client){client.removeAllListeners();try{client.terminate();}catch{}}
 }
 async stop(){
  if(this.stopped)return;this.stopped=true;this.generation++;clearTimeout(this.reconnectTimer);this.reconnectTimer=null;this.clearConnection();
  this.store.status(this.game,'stopped');
 }
 async waitForStreaming(timeoutMs=15000){
  const start=Date.now();
  while(!this.stopped&&Date.now()-start<timeoutMs){
   if(this.store.games?.get(this.game.key)?.status==='streaming')return true;
   await new Promise(resolve=>setTimeout(resolve,250));
  }
  return false;
 }
}

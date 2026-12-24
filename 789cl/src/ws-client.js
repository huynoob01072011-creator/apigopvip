import WebSocket from 'ws';
import { encode,decode } from '@msgpack/msgpack';
import { HttpsProxyAgent } from 'https-proxy-agent';
import { redact } from './redact.js';
import { c789Origin } from './c789-url.js';
export function decodeFrame(data,binary=false) {return binary?decode(new Uint8Array(data)):JSON.parse(data.toString());}
export class GameSocket {
 constructor(game,session,store,{password='',WebSocketClass=WebSocket,reconnect=true,openTimeoutMs=20000,idleTimeoutMs=120000}={}){this.games=Array.isArray(game)?game:[game];game=this.games[0];Object.assign(this,{game,session,store,password,WebSocketClass,reconnect,openTimeoutMs,idleTimeoutMs});this.stopped=false;this.attempt=0;this.generation=0;this.ping=0;this.timers=[];}
 async start(){this.stopped=false;return this.connect();}
 async connect(){
  if(this.stopped)return;const generation=++this.generation;this.clearTimers();this.status('connecting');
  try {
   await this.session.refresh();if(this.stopped||generation!==this.generation)return;
   const url=new URL(this.game.url);if(this.game.tokenQuery)url.searchParams.set('token',this.session.wsToken);
   const proxy=process.env.HTTPS_PROXY||process.env.HTTP_PROXY;
   this.socket=new this.WebSocketClass(url.href,{...(proxy?{agent:new HttpsProxyAgent(proxy)}:{}),origin:c789Origin(),handshakeTimeout:this.openTimeoutMs,maxPayload:10*1024*1024});
   const socket=this.socket;let loggedIn=false,lastData=Date.now();
   socket.on('open',()=>{
    if(this.stopped||generation!==this.generation)return;
    this.send([1,this.game.zone,this.game.loginUsername==='empty'?'':this.session.username,this.game.loginPassword==='empty'?'':this.password,this.session.loginOptions(this.game.loginExtra)]);
    this.timers.push(setTimeout(()=>{if(!loggedIn)socket.close(1000,'login timeout')},this.openTimeoutMs));
    this.timers.push(setInterval(()=>{if(loggedIn)this.send([7,this.game.pingZone||this.game.zone,++this.ping,0]);if(Date.now()-lastData>this.idleTimeoutMs)socket.close(1000,'data timeout')},5000));
   });
   socket.on('message',(data,binary)=>{
    if(this.stopped||generation!==this.generation)return;
    try {
     const frame=decodeFrame(data,binary);
     if(Array.isArray(frame)&&frame[0]===1){
      if(frame[1]===true){loggedIn=true;this.attempt=0;this._authRetries=0;this.status('authenticated');for(const target of this.games)for(const payload of target.subscriptions)this.send([6,target.zone,target.plugin,payload]);}
      else if((this._authRetries=(this._authRetries||0)+1)<=2){this.status('auth_retry','Server rejected socket token; refreshing session');Promise.resolve(this.session.refresh({force:true})).catch(()=>{}).finally(()=>socket.close());}
      else{this.status('authentication_failed','Server rejected socket login');socket.close();}
      return;
     }
     if(Array.isArray(frame)&&frame[0]===2){this.status('logged_out','Server ended session');socket.close();return;}
     if(this.game.joinRoom&&Array.isArray(frame)&&frame[0]===5&&frame[1]?.cmd===307&&frame[1]?.ri){const room=frame[1].ri;this.send([3,this.game.zone,room.rid,room.pwd||'']);return;}
     if(Array.isArray(frame)&&frame[0]===5&&frame[1]?.cmd===100)return;
     const payload=Array.isArray(frame)?frame[1]:frame;const targets=this.games.length===1?this.games:this.games.filter(g=>payload?.gid===g.gameId);let accepted=false;for(const target of targets)accepted=!!this.store.ingest(target,frame)||accepted;if(accepted)lastData=Date.now();
    }catch(error){this.status('decode_error',redact(error.message));}
   });
   socket.on('error',error=>this.status('error',redact(error.message)));
   socket.on('close',()=>{
    if(generation!==this.generation)return;this.clearTimers();if(this.stopped)return;
    this.status('disconnected');if(this.reconnect){const delay=Math.min(30000,1000*2**Math.min(this.attempt++,5));this.timers.push(setTimeout(()=>this.connect(),delay));}
   });
  }catch(error){this.status('error',redact(error.message));if(this.reconnect&&!this.stopped)this.timers.push(setTimeout(()=>this.connect(),15000));}
 }
 status(status,error=null){for(const target of this.games)this.store.status(target,status,error);}
 send(frame){if(this.socket?.readyState===WebSocket.OPEN)this.socket.send(this.game.encoding==='msgpack'?encode(frame):JSON.stringify(frame));}
 clearTimers(){for(const timer of this.timers){clearTimeout(timer);clearInterval(timer)}this.timers=[];}
 stop(){this.stopped=true;this.generation++;this.clearTimers();this.socket?.terminate();this.status('stopped');}
}

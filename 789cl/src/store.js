import { mkdir, appendFile, writeFile, readFile, rename } from 'node:fs/promises';
import { join } from 'node:path';
import { redact } from './redact.js';
import { normalize, historyLists, sessionId } from './normalize.js';
export class Store {
  constructor({ directory = 'data', limit = 2000, onEvent = null } = {}) { this.directory=directory; this.limit=limit; this.onEvent=onEvent; this.games=new Map(); this.queue=Promise.resolve(); this.error=null; }
  state(game) { if (!this.games.has(game.key)) this.games.set(game.key,{ key:game.key,name:game.name,status:'starting',currentSessionId:null,latest:null,snapshot:null,history:[],results:[],messages:0,lastDataAt:null }); return this.games.get(game.key); }
  async init(games) {
    await mkdir(this.directory,{recursive:true,mode:0o700});
    for (const game of games) {
      const state=this.state(game);
      try {
        const previous=JSON.parse(await readFile(join(this.directory,`${game.key}.json`),'utf8'));
        state.history=(previous.history||[]).slice(-this.limit); state.results=(previous.results||[]).slice(-this.limit);
      } catch(error) { if(error.code!=='ENOENT' && !(error instanceof SyntaxError))throw error; }
    }
  }
  status(game,status,error=null) { const state=this.state(game);if(status==='stopped'&&state.status!=='stopped')state.lastRunningStatus=state.status;state.status=status;if(status!=='stopped')state.error=error?String(redact(error)):null;if(error)state.lastError=String(redact(error));this.persist(game); }
  ingest(game,frame,source='wss',kind=null) {
    const state=this.state(game), event=normalize(game,frame,state.currentSessionId); if(!event)return null;
    if(kind)event.kind=kind;
    if(game.key==='sun-phung'){
      if(event.command===904)state.lastFlight=null;
      if(event.command===914&&typeof event.payload.aM==='number')state.lastFlight={sessionId:event.sessionId,rate:event.payload.aM};
      if(event.command===907)event.payload={...event.payload,lastFlightRate:state.lastFlight?.sessionId===event.sessionId?state.lastFlight.rate:null,rateSource:'last-flight-event'};
    }
    const safe=redact(event);state.latest=safe;state.lastDataAt=safe.at;state.messages++;state.status='streaming';state.error=null;
    if(event.sessionId!==null)state.currentSessionId=event.sessionId;
    if(event.kind==='snapshot')state.snapshot=safe;
    for(const list of historyLists(event.payload)) {
      for(let i=0;i<list.items.length;i++) {
        const item=list.items[i], id=item&&typeof item==='object'?sessionId(item):null;
        this.addHistory(state,{source:'server',field:list.key,sessionId:id,item:redact(item)},id===null?`${list.key}:${JSON.stringify(redact(item))}:${i}`:`${list.key}:${id}`);
      }
    }
    if(event.kind==='result') {
      const result={source:source==='https-history'?'server':'observed',sessionId:event.sessionId,command:event.command,at:event.at,payload:safe.payload};
      const key=event.sessionId!==null?`${event.sessionId}:${event.command}`:JSON.stringify(safe.payload);
      if(!state.results.some(r=>r.key===key)){state.results.push({key,...result});state.results=state.results.slice(-this.limit);}
      this.addHistory(state,result,`observed:${key}`);
    }
    this.enqueue(async()=>appendFile(join(this.directory,`${game.key}.jsonl`),JSON.stringify({source,...safe})+'\n'));
    this.persist(game);this.onEvent?.({source,...safe});return safe;
  }
  addHistory(state,item,key) { if(!state.history.some(x=>x.key===key))state.history.push({key,...item});state.history=state.history.slice(-this.limit); }
  persist(game) {
    const snapshot=JSON.stringify(this.state(game));
    this.enqueue(async()=>{const file=join(this.directory,`${game.key}.json`);await writeFile(file+'.tmp',snapshot);await rename(file+'.tmp',file);});
  }
  enqueue(operation) {this.queue=this.queue.then(operation).catch(error=>{this.error=error;});}
  async flush(){await this.queue;if(this.error)throw this.error;}
  list(){return [...this.games.values()].map(({key,name,status,messages,lastDataAt,error})=>({key,name,status,messages,lastDataAt,error}));}
}

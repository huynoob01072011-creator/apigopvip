import { decodeFrame } from './ws-client.js';
export function isSicboResult(snapshot){return [3,4].includes(Number(snapshot.state))&&!!snapshot.lastGameResults?.diceResult;}
const readSicbo = () => {
 const cc=window.cc;if(!cc?.director?.getScene())return {pending:true};let director;
 const walk=node=>{for(const component of node.components)if(cc.js.getClassName(component)==='GameDirector3979')director=component;node.children.forEach(walk);};
 walk(cc.director.getScene());const writer=director?._writer;
 if(!writer?._currPlaySessionNum)return {pending:true};
 return {state:director._currState?._stName,sessionId:writer._currPlaySessionNum,md5:writer._md5,keyResult:writer._keyResult,lastGameResults:writer._lastGameResults,resultHistory:writer._resultHistory,lastGateBonus:writer._lastGateBonus,lastGateBonusResult:writer._lastGateBonusResult};
};
export function observeBrowserMiniGame(page,game,store){
 page.on('websocket',socket=>{
  if(!socket.url().includes('websocket.azhkthg1.net/wsbinary'))return;
  socket.on('framereceived',({payload})=>{
   try{const frame=decodeFrame(Buffer.isBuffer(payload)?payload:Buffer.from(payload),Buffer.isBuffer(payload));if(Array.isArray(frame)&&frame[0]===5&&frame[1]?.cmd!==100)store.ingest(game,frame,'browser-wss');}catch(error){store.status(game,'decode_error',error.message);}
  });
 });
}
export class SicboClient {
 constructor(game,session,store){Object.assign(this,{game,session,store});this.stopped=false;this.timer=null;this.signature=null;this.ticking=false;}
 async start(){
  const page=this.session.page;if(!page)throw new Error('Sicbo requires a browser login with SUNWIN_USERNAME and SUNWIN_PASSWORD.');
  this.store.status(this.game,'loading_browser_game');
  await page.waitForFunction(()=>{
   let found=false;const walk=n=>{if(n.name==='ico_sicbo'&&n.activeInHierarchy)found=true;else n.children.forEach(walk);};const scene=window.cc?.director?.getScene();if(scene)walk(scene);return found;
  },null,{timeout:120000});
  await page.waitForTimeout(2500);
  await page.evaluate(()=>{
   let icon;const walk=n=>{if(n.name==='ico_sicbo')icon=n;else n.children.forEach(walk);};walk(window.cc.director.getScene());const button=icon?.getChildByName('Button')?.getComponent(window.cc.Button);
   if(!button?.interactable)throw new Error('Sicbo lobby entry unavailable');button.node.emit('click',button);
  });
  await page.waitForFunction(()=>{
   let ready=false;const walk=n=>{for(const c of n.components)if(window.cc.js.getClassName(c)==='GameDirector3979'&&c._writer?._currPlaySessionNum)ready=true;n.children.forEach(walk);};const scene=window.cc?.director?.getScene();if(scene)walk(scene);return ready;
  },null,{timeout:120000});
  await this.tick();this.timer=setInterval(()=>this.tick(),1500);
 }
 async tick(){
  if(this.stopped||this.ticking)return;this.ticking=true;
  try{
   const snapshot=await this.session.page.evaluate(readSicbo);if(snapshot.pending){this.store.status(this.game,'waiting_browser_state');return;}
   const signature=JSON.stringify(snapshot);if(signature===this.signature)return;this.signature=signature;
   const history=typeof snapshot.resultHistory==='string'?snapshot.resultHistory.split(',').filter(Boolean):Array.isArray(snapshot.resultHistory)?snapshot.resultHistory:[];
   const payload={...snapshot,history};const result=isSicboResult(snapshot);
   this.store.ingest(this.game,payload,'browser-decoded',result?'result':'snapshot');
  }catch(error){this.store.status(this.game,'error',error.message);}finally{this.ticking=false;}
 }
 stop(){this.stopped=true;clearInterval(this.timer);this.store.status(this.game,'stopped');}
}

import { createServer } from 'node:http';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
const dashboardHtml=readFileSync(fileURLToPath(new URL('./dashboard.html',import.meta.url)),'utf8');
export function createApi(store,{host='127.0.0.1',port=3000}={}) {
 const server=createServer((request,response)=>{
  const send=(code,data,type='application/json; charset=utf-8')=>{response.statusCode=code;response.setHeader('content-type',type);response.setHeader('cache-control','no-store');response.end(typeof data==='string'?data:JSON.stringify(data));};
  if(request.method!=='GET')return send(405,{error:'Read-only API: GET only'});
  const url=new URL(request.url,'http://localhost'),parts=url.pathname.split('/').filter(Boolean);
  if(url.pathname==='/')return send(200,dashboardHtml,'text/html; charset=utf-8');
  if(url.pathname==='/health')return send(200,{games:store.list(),storageError:store.error?.message||null});
  if(url.pathname==='/games')return send(200,store.list());
  if(parts[0]!=='games'||!parts[1])return send(404,{error:'Unknown endpoint'});
  const state=store.games.get(parts[1]);if(!state)return send(404,{error:'Unknown game'});
  if(parts.length===2)return send(200,state);
  if(!['history','results','latest','snapshot'].includes(parts[2]))return send(404,{error:'Unknown endpoint'});
  let value=state[parts[2]];if(Array.isArray(value)){const limit=Number(url.searchParams.get('limit')||100);if(!Number.isInteger(limit)||limit<1||limit>2000)return send(400,{error:'limit must be an integer from 1 to 2000'});value=value.slice(-limit);}
  send(200,{game:state.key,status:state.status,lastDataAt:state.lastDataAt,data:value});
 });
 return new Promise((resolve,reject)=>{server.once('error',reject);server.listen(port,host,()=>{server.off('error',reject);resolve(server);});});
}

import http from 'node:http';
import {DatabaseSync} from 'node:sqlite';
import fs from 'node:fs/promises';
import path from 'node:path';
import {sqliteBinding} from './sqlite-binding.mjs';
import {handleOwnedRequest,collectScheduledOnce} from '../app/lib/owned-engine.mjs';
import {handleRankingRequest} from '../app/lib/rankings.mjs';
import {OwnedStore} from '../app/lib/owned-store.mjs';
import {acquireDataLock,resetInterrupted} from './local-data.mjs';
import {scheduleStatus} from '../app/lib/owned-scheduler.mjs';
const port=Number(process.env.DRAMAPULSE_PORT||5173),dataDir=path.resolve(process.env.DRAMAPULSE_DATA_DIR||'data'),publicRoot=path.resolve('local-dist');
if(!Number.isInteger(port)||port<1024||port>65535)throw new Error('本机端口无效');
await fs.access(path.join(publicRoot,'index.html'));await fs.mkdir(dataDir,{recursive:true});
const dataLock=await acquireDataLock(dataDir);
const database=new DatabaseSync(dataLock.file);database.exec('PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS ranking_state(key text PRIMARY KEY NOT NULL,value text NOT NULL)');resetInterrupted(database,Date.now(),{preserveOfficialSchedule:true});
const binding=sqliteBinding(database),store=new OwnedStore(binding),background=new Set();
let timer=null,stopping=false,tickPromise=null,scheduleGeneration=0;
function track(promise){background.add(promise);promise.catch(e=>console.error('独立采集：',String(e.message).slice(0,160))).finally(()=>background.delete(promise));}
async function schedule(){const generation=++scheduleGeneration;clearTimeout(timer);if(stopping)return;const state=await scheduleStatus(store,'local');if(generation!==scheduleGeneration||!state.enabled||stopping)return;
 timer=setTimeout(()=>{if(tickPromise){void schedule();return;}const promise=collectScheduledOnce(binding,{budgetMs:120000}).then(({job,skipped})=>{if(job)console.log(new Date().toLocaleString('zh-CN'),'官方计划',job.status,job.candidate_count,'个候选',job.failed_sources||0,'源失败');return {job,skipped};});tickPromise=promise;track(promise);promise.finally(()=>{tickPromise=null;void schedule();}).catch(()=>{});},Math.max(500,Math.min(60000,Date.parse(state.next_at)-Date.now()+100)));
}
void schedule();
const json=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'}});
const types={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.svg':'image/svg+xml','.png':'image/png','.ico':'image/x-icon','.json':'application/json','.zip':'application/zip'};
const server=http.createServer(async(req,res)=>{
 try{
  if(req.headers.host!==`127.0.0.1:${port}`&&req.headers.host!==`localhost:${port}`){res.writeHead(403);res.end('本机访问限定');return;}
  const url=new URL(req.url,'http://'+req.headers.host);let chunks=[],size=0;
  for await(const chunk of req){size+=chunk.length;if(size>4000){res.writeHead(413);res.end('Request too large');return;}chunks.push(chunk);}
  const request=new Request(url,{method:req.method,headers:req.headers,...(['GET','HEAD'].includes(req.method)?{}:{body:Buffer.concat(chunks)})});
  let response;
  const access={localPreview:true},opts={access,localRuntime:true,budgetMs:120000,background:track,onScheduleChange:()=>void schedule(),storageStatus:async()=>({database_file_bytes:(await fs.stat(dataLock.file)).size,wal_bytes:await fs.stat(dataLock.file+'-wal').then(s=>s.size).catch(()=>0)})};
  if(url.pathname.startsWith('/api/owned/'))response=await handleOwnedRequest(request,binding,opts);
  else if(url.pathname.startsWith('/api/')){
   if(req.method!=='GET'||url.pathname==='/api/update')response=json({retired:true,detail:'旧第三方更新已停用'},410);
   else{response=await handleRankingRequest(request,binding,{access});if(url.pathname==='/api/boards'&&response.ok){const data=await response.json();response=json({...data,can_update:false,plan:{status:'retired',time:null},source_update_time:'历史参考'});}}
  }else{
   const file=path.resolve(publicRoot,'.'+decodeURIComponent(url.pathname==='/'||url.pathname==='/archive'?'/index.html':url.pathname==='/guide'?'/guide.html':url.pathname));
   if(file!==publicRoot&&!file.startsWith(publicRoot+path.sep))response=json({detail:'地址无效'},400);
   else{try{const data=await fs.readFile(file);response=new Response(data,{headers:{'Content-Type':types[path.extname(file)]||'application/octet-stream','Cache-Control':url.pathname.startsWith('/assets/')?'public,max-age=31536000,immutable':'no-cache'}});}catch{response=json({detail:'页面不存在'},404);}}
  }
  res.writeHead(response.status,Object.fromEntries(response.headers));res.end(Buffer.from(await response.arrayBuffer()));
 }catch(error){res.writeHead(500,{'Content-Type':'text/plain; charset=utf-8'});res.end('本机服务暂时无法处理请求');console.error(String(error.message).slice(0,160));}
});
server.listen(port,'127.0.0.1',()=>console.log(`DramaPulse 独立本机版：http://127.0.0.1:${port}\n数据库：${dataDir}\n官方直接采集，无需Codex或模型；新官方计划可在界面开启，重启保留选择。Ctrl+C 停止。`));
async function stop(){if(stopping)return;stopping=true;clearTimeout(timer);server.close();await Promise.allSettled([...background]);database.close();await dataLock.release();process.exit(0);}
process.on('SIGINT',stop);process.on('SIGTERM',stop);

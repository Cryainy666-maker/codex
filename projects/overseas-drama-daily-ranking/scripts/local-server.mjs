import http from 'node:http';
import {DatabaseSync} from 'node:sqlite';
import fs from 'node:fs/promises';
import path from 'node:path';
import {sqliteBinding} from './sqlite-binding.mjs';
import {handleOwnedRequest,collectScheduledOnce} from '../app/lib/owned-engine.mjs';
import {handleRankingRequest} from '../app/lib/rankings.mjs';
import {handleManjuRequest} from '../app/lib/manju-top5.mjs';
import {OwnedStore} from '../app/lib/owned-store.mjs';
import {acquireDataLock,resetInterrupted} from './local-data.mjs';
import {scheduleStatus} from '../app/lib/owned-scheduler.mjs';
import {createRuntimeControl} from './runtime-control.mjs';

const port=Number(process.env.DRAMAPULSE_PORT||5173),dataDir=path.resolve(process.env.DRAMAPULSE_DATA_DIR||'data'),publicRoot=path.resolve('local-dist'),packageRoot=await fs.realpath('.');
if(!Number.isInteger(port)||port<1024||port>65535)throw new Error('本机端口无效');
await fs.access(path.join(publicRoot,'index.html'));await fs.mkdir(dataDir,{recursive:true});
let dataLock=null,database=null,binding=null,store=null,runtime=null,server=null,timer=null,tickPromise=null,stopping=false,closePromise=null,scheduleGeneration=0,ready=false;
const background=new Set(),lifetime=new AbortController();
const json=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'}});
const types={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.svg':'image/svg+xml','.png':'image/png','.ico':'image/x-icon','.json':'application/json','.zip':'application/zip'};
const sourceFetch=(url,options={})=>fetch(url,{...options,signal:options.signal?AbortSignal.any([options.signal,lifetime.signal]):lifetime.signal});
function track(promise){background.add(promise);promise.catch(e=>console.error('独立采集：',String(e.message).slice(0,160))).finally(()=>background.delete(promise));}
function queueSchedule(){void schedule().catch(error=>{console.error('计划状态：',String(error.message).slice(0,160));if(!stopping)timer=setTimeout(queueSchedule,60000);});}
async function schedule(){
 const generation=++scheduleGeneration;clearTimeout(timer);if(stopping||!ready)return;
 const state=await scheduleStatus(store,'local'),next=Date.parse(state.next_at);
 if(generation!==scheduleGeneration||!state.enabled||stopping||!Number.isFinite(next))return;
 timer=setTimeout(()=>{
  if(stopping)return;if(tickPromise){queueSchedule();return;}
  const promise=collectScheduledOnce(binding,{budgetMs:120000,fetcher:sourceFetch}).then(({job,skipped})=>{if(job)console.log(new Date().toLocaleString('zh-CN'),'官方计划',job.status,job.candidate_count,'个候选',job.failed_sources||0,'源失败');return {job,skipped};});
  tickPromise=promise;track(promise);promise.finally(()=>{tickPromise=null;queueSchedule();}).catch(()=>{});
 },Math.max(500,Math.min(60000,next-Date.now()+100)));
}
async function handle(req,res){
 try{
  if(req.headers.host!=='127.0.0.1:'+port&&req.headers.host!=='localhost:'+port){res.writeHead(403);res.end('本机访问限定');return;}
  if(!ready||stopping){res.writeHead(503,{'Connection':'close'});res.end(stopping?'服务正在停止':'服务正在启动');return;}
  const url=new URL(req.url,'http://'+req.headers.host);let chunks=[],size=0;
  for await(const chunk of req){size+=chunk.length;if(size>4000){res.writeHead(413);res.end('Request too large');return;}chunks.push(chunk);}
  if(stopping){res.writeHead(503,{'Connection':'close'});res.end('服务正在停止');return;}
  const request=new Request(url,{method:req.method,headers:req.headers,...(['GET','HEAD'].includes(req.method)?{}:{body:Buffer.concat(chunks)})});
  const access={localPreview:true},opts={access,localRuntime:true,budgetMs:120000,fetcher:sourceFetch,background:track,onScheduleChange:queueSchedule,storageStatus:async()=>({database_file_bytes:(await fs.stat(dataLock.file)).size,wal_bytes:await fs.stat(dataLock.file+'-wal').then(s=>s.size).catch(()=>0)})};
  let response;
  if(url.pathname==='/api/runtime/health')response=req.method==='GET'?json(runtime?runtime.health():{phase:'ready',managed:false,port}):json({detail:'只读运行状态'},405);
  else if(url.pathname.startsWith('/api/manju/'))response=await handleManjuRequest(request,binding,opts);
  else if(url.pathname.startsWith('/api/owned/'))response=await handleOwnedRequest(request,binding,opts);
  else if(url.pathname.startsWith('/api/')){
   if(req.method!=='GET'||url.pathname==='/api/update')response=json({retired:true,detail:'旧第三方更新已停用'},410);
   else{response=await handleRankingRequest(request,binding,{access});if(url.pathname==='/api/boards'&&response.ok){const data=await response.json();response=json({...data,can_update:false,plan:{status:'retired',time:null},source_update_time:'历史参考'});}}
  }else{
   const file=path.resolve(publicRoot,'.'+decodeURIComponent(['/','/archive','/publisher','/radar'].includes(url.pathname)?'/index.html':url.pathname==='/guide'?'/guide.html':url.pathname));
   if(file!==publicRoot&&!file.startsWith(publicRoot+path.sep))response=json({detail:'地址无效'},400);
   else{try{const data=await fs.readFile(file);response=new Response(data,{headers:{'Content-Type':types[path.extname(file)]||'application/octet-stream','Cache-Control':url.pathname.startsWith('/assets/')?'public,max-age=31536000,immutable':'no-cache'}});}catch{response=json({detail:'页面不存在'},404);}}
  }
  res.writeHead(response.status,Object.fromEntries(response.headers));res.end(Buffer.from(await response.arrayBuffer()));
 }catch(error){if(!res.headersSent){res.writeHead(500,{'Content-Type':'text/plain; charset=utf-8'});res.end('本机服务暂时无法处理请求');}else res.destroy();console.error(String(error.message).slice(0,160));}
}
function drainAndClose(){
 if(closePromise)return closePromise;stopping=true;ready=false;++scheduleGeneration;clearTimeout(timer);
 lifetime.abort(new Error('本机服务停止'));
 // Revoke every pending owner synchronously before any awaited network drain.
 // Formal observations, success pointers and explicit official-plan settings are preserved.
 if(database)resetInterrupted(database,Date.now(),{preserveOfficialSchedule:true});
 closePromise=(async()=>{const closed=server?.listening?new Promise(resolve=>{server.close(resolve);server.closeIdleConnections();}):Promise.resolve();await Promise.allSettled([...background]);await closed;database?.close();database=null;await dataLock?.release();dataLock=null;})();
 return closePromise;
}
async function stop(){if(runtime){await runtime.requestStop();return;}const deadline=setTimeout(()=>process.exit(2),15000);try{await drainAndClose();clearTimeout(deadline);process.exit(0);}catch{clearTimeout(deadline);process.exit(2);}}
try{
 dataLock=await acquireDataLock(dataDir);
 if(process.env.DRAMAPULSE_RUNTIME_MANAGED==='1')runtime=await createRuntimeControl({package_root:packageRoot,data_dir:dataLock.dir,port,onStop:drainAndClose});
 server=http.createServer((req,res)=>void handle(req,res));
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(port,'127.0.0.1',resolve);});
 if(stopping)throw new Error('启动已取消');
 database=new DatabaseSync(dataLock.file);database.exec('PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS ranking_state(key text PRIMARY KEY NOT NULL,value text NOT NULL)');resetInterrupted(database,Date.now(),{preserveOfficialSchedule:true});
 binding=sqliteBinding(database,{canWrite:()=>ready&&!stopping});store=new OwnedStore(binding);ready=true;runtime?.markReady();queueSchedule();
 console.log('DramaPulse 独立本机版：http://127.0.0.1:'+port+'\n数据库：'+dataDir+'\n官方直接采集，无需Codex或模型；自动计划仅采集明确选择的平台，重启保留选择。');
}catch(error){
 try{await drainAndClose();}finally{await runtime?.close();}throw error;
}
process.on('SIGINT',()=>void stop());process.on('SIGTERM',()=>void stop());

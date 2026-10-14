import {SOURCES,collectOfficialCatalog,verifyOfficialEntry} from './source-adapters.mjs';
import {OwnedStore} from './owned-store.mjs';
import ownedInitial from './owned-initial.mjs';
import ownedMultiInitial from './owned-multi-initial.mjs';
import {sourceById,entryVersion} from './source-registry.mjs';
import {authorizedWriter} from './rankings.mjs';
const json=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'}});
const cleanError=error=>error?.name==='AbortError'?'官网读取超时':String(error?.message||'官网暂时无法读取').slice(0,200);
export async function seedOwned(store){
 if(ownedInitial?.catalog&&!await store.get('own:seed:v4')){
  if(await store.get('own:meta:reelshort'))await store.set('own:seed:v4',{ready:true,existing_catalogue:true});
  else await store.seedInitial(ownedInitial.catalog,ownedInitial.observed_at,ownedInitial.entries,ownedInitial.last_attempt);
 }
 for(const seed of ownedMultiInitial)if(seed?.catalog&&!await store.get('own:seed:'+seed.catalog.platform)){
  const platform=seed.catalog.platform;
  if(await store.get('own:meta:'+platform))await store.set('own:seed:'+platform,{ready:true,existing_catalogue:true});
  else await store.seedInitial(seed.catalog,seed.observed_at,seed.entries,seed.last_attempt);
 }
}
async function advanceLinks(store,job,options={}){
 const clock=options.clock||Date.now,start=options.startedAt??clock(),budget=options.budgetMs||24000;
 const snapshot=await store.get('own:snapshot:'+job.snapshot_id);
 if(!snapshot)throw new Error('候选快照缺失');
 const byId=new Map(snapshot.rows.map(row=>[row.id,row]));
 for(;job.cursor<job.link_ids.length;){
  if(clock()-start+12000>budget)break;
  if(!await store.renew(job.platform,job.token,clock()))throw new Error('任务写入权已过期，请重新采集');
  const slice=job.link_ids.slice(job.cursor,job.cursor+3);
  const entries=await Promise.all(slice.map(async id=>{const row=byId.get(id);if(!row)throw new Error('作品身份已改变');return {row,entry:await verifyOfficialEntry(row,options)};}));
  await store.saveLinksOwned(job,entries,clock());
  job.cursor+=slice.length;job.verified_links+=entries.filter(e=>e.entry.status==='verified').length;job.pending_links+=entries.filter(e=>e.entry.status!=='verified').length;
  job.updated_at=new Date(clock()).toISOString();
  await store.set('own:job:'+job.id,job);
 }
 job.status=job.cursor<job.link_ids.length?'partial':'completed';job.stage=job.status==='completed'?'done':'links';job.completed_at=job.status==='completed'?new Date(clock()).toISOString():null;
 await store.set('own:job:'+job.id,job);
 await store.attempt(job,clock());
 if(job.status==='completed')await store.finish(job,clock());
 return job;
}
export async function executeOwnedJob(store,job,options={}){
 const clock=options.clock||Date.now,startedAt=clock();
 if(!options.alreadyClaimed&&!await store.claimJob(job,clock()))return await store.get('own:job:'+job.id)||job;
 try{
  await store.attempt(job,clock());
  if(job.stage==='catalog'){
   job.status='running';job.updated_at=new Date(clock()).toISOString();await store.set('own:job:'+job.id,job);
   const catalog=await collectOfficialCatalog(job.platform,{...options,catalogCheckpoint:job.catalog_checkpoint,catalogBudgetMs:Math.max(1000,(options.budgetMs||24000)-(clock()-startedAt)-2000)});
   if(!await store.renew(job.platform,job.token,clock()))throw new Error('任务写入权已过期，请重新采集');
   const {entries:sourceEntries,...catalogData}=catalog;
   const capture=await store.capture(catalogData,clock());
   if(sourceEntries?.length)await store.saveLinksOwned(job,sourceEntries,clock());
   const meta=await store.get('own:meta:'+job.platform);
   const [current,hour,day]=await Promise.all([store.board(job.platform,{limit:20}),store.board(job.platform,{sort:'1h',limit:20}),store.board(job.platform,{sort:'24h',limit:20})]);
   const top=[...new Map([...current.rows,...hour.rows,...day.rows].map(r=>[r.id,r])).values()],cached=await store.links(top);
   const now=clock();
   job.snapshot_id=capture.snapshot.id;job.observed_at=capture.observation.observed_at;job.candidate_count=catalog.rows.length;job.known_work_count=meta.known_work_count;job.content_unchanged=capture.observation.unchanged;
   job.link_ids=top.filter(row=>{const link=cached.get('own:link:'+row.id);return link?.status!=='verified'||link.verification_version!==entryVersion(row.platform)||link.original_title!==row.original_title||link.language!==row.language||now-Date.parse(link.checked_at)>7*86400000;}).map(row=>row.id);
   delete job.catalog_checkpoint;job.cached_verified_links=top.length-job.link_ids.length;job.stage='links';job.cursor=0;job.verified_links=0;job.pending_links=0;job.status='running';await store.set('own:job:'+job.id,job);
  }
  const result=await advanceLinks(store,job,{...options,startedAt});await store.attempt(result,clock());return result;
 }catch(error){
  if(error.catalog_checkpoint){job.catalog_checkpoint=error.catalog_checkpoint;job.catalog_done=error.catalog_checkpoint.cursor;job.catalog_total=error.catalog_checkpoint.candidates.length;job.status='partial';job.updated_at=new Date(clock()).toISOString();await store.set('own:job:'+job.id,job);await store.attempt(job,clock());return job;}
  job.status='failed';job.error=cleanError(error);job.completed_at=new Date(clock()).toISOString();
  if(job.stage==='catalog'&&await store.get('own:active:'+job.platform)===job.id)await store.fail(job.platform,job.error,clock());
  await store.set('own:job:'+job.id,job);await store.attempt(job,clock());await store.finish(job,clock());return job;
 }
}
export async function createOwnedJob(store,platform,options={}){
 if(!sourceById(platform)?.enabled)throw new Error('该来源尚未接入');
 const clock=options.clock||Date.now,at=clock();
 const active=await store.get('own:active:'+platform);
 if(active){const job=await store.get('own:job:'+active);if(job&&['queued','running','partial'].includes(job.status)&&at-Date.parse(job.started_at)<120000)return {job,reused:true};}
 const token=await store.acquire(platform,at);if(!token)return {job:null,retry_after:20};
 const job={id:crypto.randomUUID(),platform,token,status:'queued',stage:'catalog',started_at:new Date(at).toISOString(),updated_at:new Date(at).toISOString(),cursor:0,link_ids:[],candidate_count:0,verified_links:0,pending_links:0,mode:options.mode||'manual'};
 await store.db.batch([store.statement('own:job:'+job.id,job),store.statement('own:active:'+platform,job.id)]);
 await store.attempt(job,at);
 return {job,reused:false};
}
export async function collectOwnedOnce(binding,options={}){
 const store=new OwnedStore(binding);await seedOwned(store);
 const created=await createOwnedJob(store,options.platform||'reelshort',options);if(!created.job)throw new Error('采集器正忙或处于冷却');
 if(created.reused&&created.job.status==='running')return created.job;
 let job=await executeOwnedJob(store,created.job,{...options,budgetMs:options.budgetMs||120000});
 while(job.status==='partial')job=await executeOwnedJob(store,job,{...options,budgetMs:options.budgetMs||120000});
 return job;
}
function publicJob(job){if(!job)return null;const view={...job};delete view.token;delete view.link_ids;delete view.catalog_checkpoint;return {...view,source_name:job.platform==='all'?'全部已接入平台':sourceById(job.platform)?.name,links_total:job.link_ids?.length||0};}
export async function createOwnedBatch(store,options={}){
 const clock=options.clock||Date.now,at=clock(),active=await store.get('own:active:all');
 if(active){const job=await store.get('own:job:'+active),lease=await store.get('own:lease:all');if(job&&['queued','running','partial'].includes(job.status)&&lease?.until>at)return {job,reused:true};}
 const token=await store.acquire('all',at);if(!token)return {job:null,retry_after:20};
 const job={id:crypto.randomUUID(),platform:'all',token,status:'queued',stage:'sources',started_at:new Date(at).toISOString(),updated_at:new Date(at).toISOString(),platforms:SOURCES.filter(s=>s.enabled).map(s=>s.id),cursor:0,child_id:null,results:[],candidate_count:0,verified_links:0,pending_links:0,mode:options.mode||'manual'};
 await store.db.batch([store.statement('own:job:'+job.id,job),store.statement('own:active:all',job.id)]);return {job,reused:false};
}
export async function executeOwnedBatch(store,job,options={}){
 const clock=options.clock||Date.now,start=clock(),budget=options.budgetMs||24000;
 if(!options.alreadyClaimed&&!await store.claimJob(job,clock()))return await store.get('own:job:'+job.id)||job;
 try{
  while(job.cursor<job.platforms.length){
   if(clock()-start+10000>budget)break;
   if(!await store.renew('all',job.token,clock()))throw new Error('总更新任务写入权已过期');
   const platform=job.platforms[job.cursor];job.current_platform=platform;job.current_source_name=sourceById(platform)?.name;
   let child=job.child_id?await store.get('own:job:'+job.child_id):null;
   if(!child){const created=await createOwnedJob(store,platform,options);if(!created.job){job.waiting_source=platform;break;}child=created.job;job.child_id=child.id;await store.set('own:job:'+job.id,job);}
   if(['queued','running','partial'].includes(child.status))child=await store.retireInactiveJob(child,clock());
   if(['queued','partial'].includes(child.status))child=await executeOwnedJob(store,child,{...options,alreadyClaimed:false,budgetMs:Math.max(1000,budget-(clock()-start))});
   job.current_stage=child.stage;job.catalog_done=child.catalog_done;job.catalog_total=child.catalog_total;job.current_cursor=child.cursor;job.current_links_total=child.link_ids?.length||0;
   if(!['completed','failed'].includes(child.status)){job.waiting_child=child.status==='running';break;}delete job.waiting_child;
   job.results.push({platform,name:sourceById(platform)?.name,job_id:child.id,status:child.status,candidate_count:child.candidate_count,verified_links:(child.cached_verified_links||0)+child.verified_links,pending_links:child.pending_links,error:child.error||null,observed_at:child.observed_at||null});
   job.candidate_count+=child.candidate_count;job.verified_links+=(child.cached_verified_links||0)+child.verified_links;job.pending_links+=child.pending_links;job.cursor++;job.child_id=null;delete job.waiting_source;
   await store.set('own:job:'+job.id,job);
  }
  job.status=job.cursor===job.platforms.length?'completed':'partial';job.stage=job.status==='completed'?'done':'sources';job.updated_at=new Date(clock()).toISOString();job.failed_sources=job.results.filter(r=>r.status==='failed').length;
  if(job.status==='completed')job.completed_at=job.updated_at;await store.set('own:job:'+job.id,job);if(job.status==='completed')await store.finish(job,clock());return job;
 }catch(error){job.status='failed';job.error=cleanError(error);await store.set('own:job:'+job.id,job);await store.finish(job,clock());return job;}
}
export async function collectAllOwnedOnce(binding,options={}){
 const store=new OwnedStore(binding);await seedOwned(store);const created=await createOwnedBatch(store,options);if(!created.job)throw new Error('总采集器正忙或处于冷却');let job=created.job;
 if(job.status==='running')return job;
 do{job=await executeOwnedBatch(store,job,{...options,budgetMs:options.budgetMs||120000});if(job.status==='partial'&&(job.waiting_source||job.waiting_child))break;}while(job.status==='partial');return job;
}
export async function handleOwnedRequest(request,binding,options={}){
 const url=new URL(request.url),path=url.pathname,store=new OwnedStore(binding),clock=options.clock||Date.now;
 try{
  await seedOwned(store);
  if(request.method==='POST'){
   if(!await authorizedWriter(request,options.access))return json({detail:'只有站长或本机采集器能启动更新'},403);
   if(request.headers.get('Sec-Fetch-Site')==='cross-site'||request.headers.get('Origin')&&request.headers.get('Origin')!==url.origin)return json({detail:'请通过本站操作'},403);
   const raw=await request.text();if(raw.length>4000)return json({detail:'请求过大'},413);
   let input;try{input=JSON.parse(raw);}catch{return json({detail:'提交内容无效'},400);}
   if(path==='/api/owned/jobs'){
    if(!input||typeof input!=='object'||Array.isArray(input)||Object.keys(input).some(k=>!['platform','mode'].includes(k))||input.platform!=='all'&&!sourceById(input.platform)?.enabled||input.mode&&!['manual','scheduled','local'].includes(input.mode))return json({detail:'采集来源或字段无效'},400);
    const created=await (input.platform==='all'?createOwnedBatch(store,{...options,mode:input.mode||'manual'}):createOwnedJob(store,input.platform,{...options,mode:input.mode||'manual'}));
    if(!created.job)return json({detail:'采集正在运行或处于短冷却',retry_after:20},429);
    if(!created.reused){const promise=(input.platform==='all'?executeOwnedBatch:executeOwnedJob)(store,created.job,options);if(options.background)options.background(promise);else await promise;}
    return json({job:publicJob(created.job),reused:created.reused},202);
   }
   if(path==='/api/owned/resume'){
    if(!input||typeof input!=='object'||Array.isArray(input)||Object.keys(input).some(k=>k!=='job_id')||typeof input.job_id!=='string'||input.job_id.length>100)return json({detail:'任务身份无效'},400);
    const job=await store.get('own:job:'+input.job_id);
    if(!job||job.status!=='partial')return json({detail:'任务无需继续或已结束'},409);
    if(!await store.claimResume(job,clock()))return json({detail:'任务已在运行或已被新任务替代'},409);
    const promise=(job.platform==='all'?executeOwnedBatch:executeOwnedJob)(store,job,{...options,alreadyClaimed:true});if(options.background)options.background(promise);else await promise;
    return json({job:publicJob(job)},202);
   }
   return json({detail:'接口不存在'},404);
  }
  if(path==='/api/owned/overview'){
   const platform=url.searchParams.get('platform')||'reelshort';if(!sourceById(platform))return json({detail:'平台不存在'},400);
   const meta=await store.get('own:meta:'+platform),active=await store.get('own:active:all')||await store.get('own:active:'+platform),values=await store.multi(SOURCES.map(s=>'own:meta:'+s.id));
   const health=await store.sourceHealth(platform,clock());
   return json({sources:SOURCES.map(s=>({...s,meta:values.get('own:meta:'+s.id)||null})),meta,health,active_job:active?publicJob(await store.get('own:job:'+active)):null,can_update:await authorizedWriter(request,options.access),third_party_updates:false,operating_mode:options.localRuntime?'独立本机后台':'托管独立采集',scheduler:options.schedulerStatus?.()||{enabled:false,kind:'manual',interval_seconds:null},recent:await store.recent(platform,clock())});
  }
  if(path==='/api/owned/board'){
   const platform=url.searchParams.get('platform')||'reelshort',sort=url.searchParams.get('sort')||'cumulative';
   if(!sourceById(platform)||!['cumulative','1h','24h'].includes(sort))return json({detail:'榜单范围无效'},400);
   const search=(url.searchParams.get('search')||'').slice(0,200),limit=Number(url.searchParams.get('limit')||20);
   if(!Number.isInteger(limit)||limit<1||limit>200)return json({detail:'条数无效'},400);
   const board=await store.board(platform,{sort,search,language:url.searchParams.get('language')||'all',limit,observationId:url.searchParams.get('observation')});
   return json({...board,source:sourceById(platform),health:await store.sourceHealth(platform,clock()),recent:await store.recent(platform,clock())});
  }
  if(path==='/api/owned/job'){
   const id=url.searchParams.get('id')||'';if(id.length>100)return json({detail:'任务身份无效'},400);
   const job=await store.get('own:job:'+id);return job?json({job:publicJob(job)}):json({detail:'任务不存在'},404);
  }
  if(path==='/api/owned/history'){
   const before=Number(url.searchParams.get('before')||Number.MAX_SAFE_INTEGER),limit=Number(url.searchParams.get('limit')||80),platform=url.searchParams.get('platform')||'reelshort';
   if(!sourceById(platform)||!Number.isSafeInteger(before)||!Number.isInteger(limit)||limit<1||limit>200)return json({detail:'历史范围无效'},400);
   return json({observations:await store.history(platform,before,limit)});
  }
  if(path==='/api/owned/contract')return json({version:6,sources:SOURCES,source_policy:'官方直接采集，第三方榜不参与更新',create_job:{path:'/api/owned/jobs',method:'POST',body:{platform:'all',mode:'manual'},platform_values:['all',...SOURCES.filter(s=>s.enabled).map(s=>s.id)]},read_job:'/api/owned/job?id={job.id}',resume_job:{path:'/api/owned/resume',method:'POST',body:{job_id:'返回的准确任务ID'}},read_board:'/api/owned/board?platform={source.id}&sort=cumulative',service_header:'X-Ranking-Service-Authorization',native_legacy_schedule_retired:true,writer_access:'平台站长或单独服务写入授权；本机仅127.0.0.1',interval_baselines:'1h/24h分别按同来源同字段同语义版本与实际字段读取时点；缩写和未公开指标均禁增量；缺失为null',catalogue_checkpoint_max_seconds:300,analysis_version:'official-evidence-rules-v2',analysis_basis:'所选观测绑定的官方简介或摘要；不代表逐集观片',source_health:'最近成功数据时间与最近尝试状态分别返回',ranking_scope:'rank_eligible=false仅发现，不进入榜单或增长基线',local_backup:{mode:'offline_sqlite_backup',max_bytes:268435456,manifest_required:true,active_writer_refused:true,previous_database_preserved:true}});
  return json({detail:'接口不存在'},404);
 }catch(error){console.error('Owned ranking:',cleanError(error));return json({detail:'独立榜单暂时无法读取，成功历史已保留'},503);}
}

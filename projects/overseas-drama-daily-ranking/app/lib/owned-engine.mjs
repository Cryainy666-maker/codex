import {SOURCES,collectOfficialCatalog,verifyOfficialEntry} from './source-adapters.mjs';
import {OwnedStore} from './owned-store.mjs';
import {calendarBoard,calendarAvailability} from './calendar-board.mjs';
import {calendarPeriod,calendarMidnight,weekMonday,CALENDAR_TIMEZONE} from './calendar-period.mjs';
import ownedInitial from './owned-initial.mjs';
import ownedMultiInitial from './owned-multi-initial.mjs';
import {sourceById,entryVersion} from './source-registry.mjs';
import {authorizedWriter} from './rankings.mjs';
import {officialSchedule,configureOfficialSchedule,scheduleStatus,dueScheduleSlots,reserveScheduleSlots,recordScheduledRun,clearSourceBackoff,failSourceBackoff} from './owned-scheduler.mjs';
import {reserveSourceRequest,restrictSource,passSummary} from './durable-catalog.mjs';
import {entryMatchesRow} from './source-entry-policy.mjs';
import {CONTENT_FILTERS} from './content-classification.mjs';
import {retentionWindow} from './retention-window.mjs';
import {observationRetention,readRetainedHistory,emptyRetainedBoard,retainedPublicBoard} from './public-retention.mjs';
import {readGoodshortComparisonRefs,goodshortReferenceValidator} from './goodshort-quality-reference.mjs';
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
 const observation=job.observation_id?await store.get('own:observation:'+job.platform+':'+job.observation_id):null;
 const byId=new Map(snapshot.rows.map(row=>[row.id,{...row,...(observation?.entry_metadata?{episode_metadata:observation.entry_metadata[row.id]??null}:{}),source_read_at:observation?.row_times?.[row.id]||row.source_read_at}]));
 for(;job.cursor<job.link_ids.length;){
  if(clock()-start+12000>budget)break;
  if(!await store.renew(job.platform,job.token,clock()))throw new Error('任务写入权已过期，请重新采集');
  const slice=job.link_ids.slice(job.cursor,job.cursor+3);
  const entries=await Promise.all(slice.map(async id=>{const row=byId.get(id);if(!row)throw new Error('作品身份已改变');return {row,entry:await verifyOfficialEntry(row,options)};}));
  await store.saveLinksOwned(job,entries,clock());
  job.cursor+=slice.length;job.verified_links+=entries.filter(e=>e.entry.status==='verified').length;job.pending_links+=entries.filter(e=>e.entry.status!=='verified').length;
  job.updated_at=new Date(clock()).toISOString();
  await store.updateJob(job,clock());
  const refusal=entries.find(e=>[403,429].includes(e.entry.http_status))?.entry||entries.find(e=>e.entry.budget_until)?.entry;
  if(refusal){const error=new Error(refusal.reason);for(const field of ['http_status','retry_after','budget_until','wait_reason'])if(refusal[field]!==undefined)error[field]=refusal[field];throw error;}
 }
 job.status=job.cursor<job.link_ids.length?'partial':'completed';job.stage=job.status==='completed'?'done':'links';job.completed_at=job.status==='completed'?new Date(clock()).toISOString():null;
 await store.updateJob(job,clock());
 await store.attempt(job,clock());
 if(job.status==='completed')await store.finish(job,clock());
 return job;
}
export async function executeOwnedJob(store,job,options={}){
 const clock=options.clock||Date.now,startedAt=clock();
 if(!options.alreadyClaimed&&!await store.claimJob(job,clock()))return await store.get('own:job:'+job.id)||job;
 if(sourceById(job.platform)?.durable_catalog||sourceById(job.platform)?.request_budgeted){
  const baseFetch=options.fetcher||fetch,sourceBudget=options.sourceBudget;let reservation=Promise.resolve(),credit=null,lastHeartbeat=-Infinity;
  const validateComparisonReferences=goodshortReferenceValidator(store);
  const sourceWrite=operation=>{const turn=reservation.then(operation);reservation=turn.catch(()=>{});return turn;};
  const reserve=()=>sourceWrite(async()=>{
   const at=clock(),hour=Math.floor(at/3600000),day=Math.floor((at+8*3600000)/86400000);
   if(!credit||credit.remaining===0||credit.hour!==hour||credit.day!==day||credit.expires<=at||credit.token!==job.token||credit.generation!==job.pass_generation){
    // Unused reservations are deliberately not refunded. A crash, lost owner or
    // time bucket change can consume capacity, but can never increase a quota.
    const value=await reserveSourceRequest(store,job,at,sourceBudget,8);
    credit={remaining:value.granted,hour,day,token:job.token,generation:job.pass_generation,expires:Math.min(at+60000,(hour+1)*3600000,(day+1)*86400000-8*3600000)};
   }
   else if(!await store.claimedWriter(job,at)){credit=null;throw new Error('来源读取写入权或代际已失效');}
   credit.remaining--;
  });
  options={...options,fetcher:async(...args)=>{await reserve();const response=await baseFetch(...args);if([403,429].includes(response.status)){try{await sourceWrite(async()=>{credit=null;await restrictSource(store,job,{http_status:response.status,retry_after:response.headers.get('retry-after')},clock());});}catch(error){await response.body?.cancel().catch(()=>{});throw error;}}return response;},
   readComparisonRefs:()=>readGoodshortComparisonRefs(store),
   resolveMissingComparisonRefs:(ids,anchor)=>readGoodshortComparisonRefs(store,{ids,anchor}),
   validateComparisonReferences,
   passIO:{read:key=>store.get(key),readMany:keys=>store.multi(keys),save:(pass,records,expected)=>store.saveCatalogPass(job,pass,records,expected,clock()),heartbeat:async()=>{const at=clock();if(at-lastHeartbeat<20000)return;if(!await store.claimedWriter(job,at)||!await store.renew(job.platform,job.token,at))throw new Error('持久采集写入权已失效');if(options.parentJob&&!await store.renew('all',options.parentJob.token,at))throw new Error('总任务写入权已失效');lastHeartbeat=at;}}};
 }
 try{
  await store.attempt(job,clock());
  if(job.stage==='catalog'){
   job.status='running';job.updated_at=new Date(clock()).toISOString();await store.updateJob(job,clock());
   const catalog=await collectOfficialCatalog(job.platform,{...options,catalogCheckpoint:await store.loadCatalogCheckpoint(job),catalogBudgetMs:Math.max(1000,(options.budgetMs||24000)-(clock()-startedAt)-2000)});
   if(!await store.renew(job.platform,job.token,clock()))throw new Error('任务写入权已过期，请重新采集');
   const {entries:sourceEntries,...catalogData}=catalog;
    const capture=await store.capture(catalogData,clock(),job,{clock});job.observed_at=capture.observation.observed_at;job.projection_ready=capture.projection_ready;job.projection_warnings=capture.projection_warnings;job.maintenance_warnings=capture.maintenance_warnings;await clearSourceBackoff(store,job,clock());
   if(sourceById(job.platform).durable_catalog)await store.archiveCatalogPass(job,capture.observation,clock());
   if(sourceEntries?.length)await store.saveLinksOwned(job,sourceEntries,clock());
   const meta=await store.get('own:meta:'+job.platform);
   const [current,hour,day,week]=await Promise.all([store.board(job.platform,{limit:20}),store.board(job.platform,{sort:'1h',limit:20}),store.board(job.platform,{sort:'24h',limit:20}),store.board(job.platform,{sort:'168h',limit:20})]);
   const top=[...new Map([...current.rows,...hour.rows,...day.rows,...week.rows].map(r=>[r.id,r])).values()],cached=await store.links(top);
   const now=clock();
   job.snapshot_id=capture.snapshot.id;job.observation_id=capture.observation.id;job.observed_at=capture.observation.observed_at;job.candidate_count=catalog.rows.length;job.known_work_count=meta.known_work_count;job.content_unchanged=capture.observation.unchanged;
   job.link_ids=top.filter(row=>{const link=cached.get('own:link:'+row.id);return link?.status!=='verified'||!entryMatchesRow(row,link)||link.verification_version!==entryVersion(row.platform)||!Number.isFinite(Date.parse(link.checked_at))||now-Date.parse(link.checked_at)>7*86400000;}).map(row=>row.id);
   delete job.catalog_checkpoint;delete job.catalog_checkpoint_ref;job.cached_verified_links=top.length-job.link_ids.length;job.stage='links';job.cursor=0;job.verified_links=0;job.pending_links=0;job.status='running';await store.updateJob(job,clock());
  }
  const result=await advanceLinks(store,job,{...options,startedAt});await store.attempt(result,clock());return result;
 }catch(error){
  if(error.quality_reference_invalid&&job.platform==='goodshort'){
   const pass=await store.get('own:catalog-pass:goodshort');
   if(pass&&pass.generation===job.pass_generation){pass.invalidated=true;pass.last_error=cleanError(error);await store.saveCatalogPass(job,pass,[],pass.generation,clock());}
  }
  if(sourceById(job.platform)?.durable_catalog||sourceById(job.platform)?.request_budgeted){if(sourceById(job.platform)?.durable_catalog){const progress=passSummary(await store.get('own:catalog-pass:'+job.platform));if(progress){job.catalog_progress=progress;job.catalog_done=progress.measured_count;job.catalog_total=progress.measure_target||progress.source_reported_total||0;}}await restrictSource(store,job,error,clock());if([403,429].includes(error.http_status)){const budget=await store.get('own:source-budget:'+job.platform);if(budget?.blocked_until){error.budget_until=budget.blocked_until;error.wait_reason='source_restricted';}}}
  if(error.durable_checkpoint){const progress={...error.durable_checkpoint,...(error.durable_checkpoint.channel==='goodshort-genres-search-v1'?{stage:'public_api'}:{})};job.catalog_progress=progress;job.catalog_done=progress.measured_count;job.catalog_total=progress.measure_target||progress.source_reported_total||0;job.status='partial';job.updated_at=new Date(clock()).toISOString();await store.updateJob(job,clock());await store.attempt(job,clock());return job;}
  if(error.budget_until){job.status='completed';job.stage=error.wait_reason==='source_restricted'?'waiting_source':'waiting_budget';job.budget_until=error.budget_until;job.fresh_read_pending=true;job.error=cleanError(error);job.completed_at=new Date(clock()).toISOString();await store.updateJob(job,clock());await store.attempt(job,clock());await store.finish(job,clock());return job;}
  if(error.catalog_checkpoint){job.catalog_checkpoint=error.catalog_checkpoint;job.catalog_done=error.catalog_checkpoint.cursor;job.catalog_total=error.catalog_checkpoint.candidates.length;job.status='partial';job.updated_at=new Date(clock()).toISOString();await store.updateJob(job,clock());await store.attempt(job,clock());return job;}
  job.status='failed';job.error=cleanError(error);job.completed_at=new Date(clock()).toISOString();
  await failSourceBackoff(store,job,clock());
  if(job.stage==='catalog'&&!job.observed_at&&await store.get('own:active:'+job.platform)===job.id)await store.fail(job.platform,job.error,clock(),job);
  await store.updateJob(job,clock());await store.attempt(job,clock());await store.finish(job,clock());return job;
 }
}
export async function createOwnedJob(store,platform,options={}){
 if(!sourceById(platform)?.enabled)throw new Error('该来源尚未接入');
 if(options.mode==='scheduled'){
  const config=await officialSchedule(store);
  if(!config.enabled||!config.source_ids.includes(platform)||sourceById(platform).schedule_enabled===false)throw new Error('该来源未选入已开启的自动计划');
 }
 const clock=options.clock||Date.now,at=clock();
 if(!options.batchChild){const parent=await store.get('own:active:all'),lease=await store.get('own:lease:all');if(parent&&lease?.until>at)return {job:null,retry_after:20};}
 const active=await store.get('own:active:'+platform);
 if(active){const job=await store.get('own:job:'+active),lease=await store.get('own:lease:'+platform);if(job&&['queued','running','partial'].includes(job.status)&&lease?.token===job.token&&lease.until>at)return {job,reused:true};}
 const token=await store.acquire(platform,at,120000,{scheduled:options.mode==='scheduled'});if(!token)return {job:null,retry_after:20};
 const job={id:crypto.randomUUID(),platform,token,status:'queued',stage:'catalog',started_at:new Date(at).toISOString(),updated_at:new Date(at).toISOString(),cursor:0,link_ids:[],candidate_count:0,verified_links:0,pending_links:0,mode:options.mode||'manual'};
 if(!await store.startJob(job,at))return {job:null,retry_after:20};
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
function publicJob(job){if(!job)return null;const view={...job};delete view.token;delete view.pass_generation;delete view.link_ids;delete view.catalog_checkpoint;delete view.catalog_checkpoint_ref;delete view.scheduled_slots;return {...view,source_name:job.platform==='all'?'全部已接入平台':sourceById(job.platform)?.name,links_total:job.link_ids?.length||0};}
export async function createOwnedBatch(store,options={}){
 const config=options.mode==='scheduled'?await officialSchedule(store):null,platforms=options.platforms||(config?config.source_ids:SOURCES.filter(s=>s.enabled).map(s=>s.id));if(!platforms.length||new Set(platforms).size!==platforms.length||platforms.some(p=>!sourceById(p)?.enabled||config&&(!config.enabled||!config.source_ids.includes(p)||sourceById(p).schedule_enabled===false)))throw new Error('采集范围无效');
 const clock=options.clock||Date.now,at=clock(),active=await store.get('own:active:all');
 if(active){const job=await store.get('own:job:'+active),lease=await store.get('own:lease:all');if(job&&['queued','running','partial'].includes(job.status)&&lease?.until>at)return {job,reused:true};}
 const token=await store.acquire('all',at,120000,{scheduled:options.mode==='scheduled',platforms});if(!token)return {job:null,retry_after:20};
 const job={id:crypto.randomUUID(),platform:'all',token,status:'queued',stage:'sources',started_at:new Date(at).toISOString(),updated_at:new Date(at).toISOString(),platforms,cursor:0,child_id:null,results:[],candidate_count:0,verified_links:0,pending_links:0,mode:options.mode||'manual',...(options.scheduledSlots?{scheduled_slots:options.scheduledSlots}:{})};
 if(!await store.startJob(job,at))return {job:null,retry_after:20};return {job,reused:false};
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
   if(!child){const created=await createOwnedJob(store,platform,{...options,batchChild:true,mode:job.mode});if(!created.job){job.waiting_source=platform;break;}child=created.job;job.child_id=child.id;await store.updateJob(job,clock());}
   if(['queued','running','partial'].includes(child.status))child=await store.retireInactiveJob(child,clock());
   if(['queued','partial'].includes(child.status))child=await executeOwnedJob(store,child,{...options,parentJob:job,alreadyClaimed:false,budgetMs:Math.max(1000,budget-(clock()-start))});
   job.current_stage=child.stage;job.catalog_done=child.catalog_done;job.catalog_total=child.catalog_total;job.current_cursor=child.cursor;job.current_links_total=child.link_ids?.length||0;
   if(!['completed','failed'].includes(child.status)){job.waiting_child=child.status==='running';break;}delete job.waiting_child;
   job.results.push({platform,name:sourceById(platform)?.name,job_id:child.id,status:child.stage.startsWith('waiting_')?child.stage:child.status,candidate_count:child.candidate_count,verified_links:(child.cached_verified_links||0)+child.verified_links,pending_links:child.pending_links,error:child.error||null,observed_at:child.observed_at||null,budget_until:child.budget_until||null});
   job.candidate_count+=child.candidate_count;job.verified_links+=(child.cached_verified_links||0)+child.verified_links;job.pending_links+=child.pending_links;job.cursor++;job.child_id=null;delete job.waiting_source;
   await store.updateJob(job,clock());
  }
  job.status=job.cursor===job.platforms.length?'completed':'partial';job.stage=job.status==='completed'?'done':'sources';job.updated_at=new Date(clock()).toISOString();job.failed_sources=job.results.filter(r=>r.status==='failed').length;job.waiting_sources=job.results.filter(r=>r.status.startsWith('waiting_')).length;
  if(job.status==='completed')job.completed_at=job.updated_at;await store.updateJob(job,clock());await recordScheduledRun(store,job,clock());if(job.status==='completed')await store.finish(job,clock());return job;
 }catch(error){job.status='failed';job.error=cleanError(error);await store.updateJob(job,clock());await store.finish(job,clock());return job;}
}
export async function collectAllOwnedOnce(binding,options={}){
 const store=new OwnedStore(binding);await seedOwned(store);const created=await createOwnedBatch(store,options);if(!created.job)throw new Error('总采集器正忙或处于冷却');let job=created.job;
 if(job.status==='running')return job;
 do{job=await executeOwnedBatch(store,job,{...options,budgetMs:options.budgetMs||120000});if(job.status==='partial'&&(job.waiting_source||job.waiting_child))break;}while(job.status==='partial');return job;
}
export async function createScheduledRun(store,options={}){
 if(!(await officialSchedule(store)).enabled)return {job:null,skipped:'disabled_or_slot_already_attempted'};
 const clock=options.clock||Date.now,slots=await dueScheduleSlots(store,clock());
 const active=await store.get('own:active:all'),running=active?await store.get('own:job:'+active):null;
 if(running?.mode==='scheduled'&&['queued','running','partial'].includes(running.status)){const lease=await store.get('own:lease:all');if(lease?.token===running.token&&lease.until>clock())return {job:running,reused:true};}
 if(!slots.length)return {job:null,skipped:'disabled_or_slot_already_attempted'};
 const created=await createOwnedBatch(store,{...options,mode:'scheduled',platforms:slots.map(s=>s.platform),scheduledSlots:slots});
 if(created.job&&!created.reused)await reserveScheduleSlots(store,created.job,slots,clock());
 if(created.reused&&created.job?.mode!=='scheduled')return {job:null,skipped:'manual_collection_running'};
 return created;
}
export async function collectScheduledOnce(binding,options={}){
 const store=new OwnedStore(binding);await seedOwned(store);const created=await createScheduledRun(store,options);if(!created.job)return created;
 let job=created.job;if(job.status==='running')return {job,reused:true};
 do{job=await executeOwnedBatch(store,job,{...options,budgetMs:options.budgetMs||120000});if(job.status==='partial'&&(job.waiting_source||job.waiting_child))break;}while(job.status==='partial');return {job,reused:created.reused};
}
export async function handleOwnedRequest(request,binding,options={}){
 const url=new URL(request.url),path=url.pathname,store=new OwnedStore(binding),clock=options.clock||Date.now;
 try{
  if(request.method==='POST'){
   if(!await authorizedWriter(request,options.access))return json({detail:'只有站长或本机采集器能启动更新'},403);
   if(request.headers.get('Sec-Fetch-Site')==='cross-site'||request.headers.get('Origin')&&request.headers.get('Origin')!==url.origin)return json({detail:'请通过本站操作'},403);
   const raw=await request.text();if(raw.length>4000)return json({detail:'请求过大'},413);
   let input;try{input=JSON.parse(raw);}catch{return json({detail:'提交内容无效'},400);}
   if(path==='/api/owned/scheduler'){
    if(!input||Array.isArray(input)||Object.keys(input).some(k=>!['enabled','source_ids'].includes(k))||typeof input.enabled!=='boolean')return json({detail:'采集设置无效'},400);
    try{await configureOfficialSchedule(store,input.enabled,clock(),input.source_ids);}catch(error){return json({detail:cleanError(error)},400);}
    options.onScheduleChange?.();return json(await scheduleStatus(store,options.localRuntime?'local':'cloud',clock()));
   }
   if(path==='/api/owned/scheduler/tick'){
    if(!input||Array.isArray(input)||Object.keys(input).length)return json({detail:'计划触发不接收自定义来源或时钟'},400);
     await seedOwned(store);
    const created=await createScheduledRun(store,options);if(!created.job)return json({skipped:created.skipped||'collection_busy',scheduler:await scheduleStatus(store,options.localRuntime?'local':'cloud',clock())});
    if(['queued','partial'].includes(created.job.status)){const promise=executeOwnedBatch(store,created.job,options);if(options.background)options.background(promise);else await promise;}
    return json({job:publicJob(created.job),reused:created.reused},202);
   }
   if(path==='/api/owned/jobs'){
    if(!input||typeof input!=='object'||Array.isArray(input)||Object.keys(input).some(k=>!['platform','mode'].includes(k))||input.platform!=='all'&&!sourceById(input.platform)?.enabled||input.mode&&!['manual','scheduled','local'].includes(input.mode))return json({detail:'采集来源或字段无效'},400);
    if(input.mode==='scheduled'){
     const config=await officialSchedule(store);
     if(!config.enabled||!config.source_ids.length||input.platform!=='all'&&(!config.source_ids.includes(input.platform)||sourceById(input.platform).schedule_enabled===false))return json({detail:'该来源未选入已开启的自动计划'},400);
    }
     await seedOwned(store);
    const created=await (input.platform==='all'?createOwnedBatch(store,{...options,mode:input.mode||'manual'}):createOwnedJob(store,input.platform,{...options,mode:input.mode||'manual'}));
    if(!created.job)return json({detail:'采集正在运行或处于短冷却',retry_after:20},429);
    if(!created.reused){const promise=(input.platform==='all'?executeOwnedBatch:executeOwnedJob)(store,created.job,options);if(options.background)options.background(promise);else await promise;}
    return json({job:publicJob(created.job),reused:created.reused,fresh_read_pending:!created.reused||created.job.stage==='catalog'||created.job.stage==='sources',request_state:created.reused&&created.job.stage==='links'?'existing_post_capture':'collecting'},202);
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
   const health=await store.sourceHealth(platform,clock()),catalog_progress=sourceById(platform).durable_catalog?passSummary(await store.get('own:catalog-pass:'+platform)):null;
   return json({sources:SOURCES.map(s=>({...s,meta:values.get('own:meta:'+s.id)||null})),meta,health,catalog_progress,active_job:active?publicJob(await store.get('own:job:'+active)):null,can_update:await authorizedWriter(request,options.access),third_party_updates:false,operating_mode:options.localRuntime?'独立本机后台':'托管独立采集',scheduler:await scheduleStatus(store,options.localRuntime?'local':'cloud',clock()),recent:await store.recent(platform,clock())});
  }
  if(path==='/api/owned/board'){
   const platform=url.searchParams.get('platform')||'reelshort',sort=url.searchParams.get('sort')||'day',content=url.searchParams.get('content')||'all';
   if(!sourceById(platform)||!['day','week','cumulative','1h','24h','168h'].includes(sort)||!CONTENT_FILTERS.includes(content))return json({detail:'榜单范围无效'},400);
   const search=(url.searchParams.get('search')||'').slice(0,200),limit=Number(url.searchParams.get('limit')||20);
   if(!Number.isInteger(limit)||limit<1||limit>200)return json({detail:'条数无效'},400);
   const calendar=sort==='day'||sort==='week',params=url.searchParams;
    if([...params.keys()].some(key=>params.getAll(key).length!==1)||calendar&&params.has('observation')||sort==='day'&&params.has('week_start')||sort==='week'&&params.has('date')||!calendar&&['date','week_start','timezone'].some(key=>params.has(key))||params.has('week'))return json({detail:'日历日期、周与观测选择不能混用'},400);
    const timezone=params.has('timezone')?params.get('timezone'):CALENDAR_TIMEZONE,date=params.has('date')?params.get('date'):undefined,weekStart=params.has('week_start')?params.get('week_start'):undefined;
    if(calendar){try{if(sort==='week'&&weekStart!==undefined&&weekMonday(weekStart)!==weekStart)throw Error();calendarPeriod({kind:sort,date:sort==='week'?weekStart:date,timezone,at:clock()});}catch{return json({detail:'纽约日历日期、周一起始或时区无效'},400);}}
    const boardOptions={sort,search,language:params.get('language')||'all',content,limit,observationId:params.get('observation')},queryAt=clock();
    let expired=null;
    if(!calendar){const meta=await store.get('own:meta:'+platform),id=boardOptions.observationId||meta?.current_observation_id;if(id){const observation=await store.raw('own:observation:'+platform+':'+id);if(observation){const retention=observationRetention(observation,queryAt);if(!retention.allowed)expired=emptyRetainedBoard(platform,{...boardOptions,meta,retention});}}}
    const rawBoard=expired||(calendar?await calendarBoard(store,platform,{kind:sort,date,weekStart,timezone,at:queryAt,search,language:boardOptions.language,content,limit}):await store.board(platform,boardOptions));
    const board=expired||await retainedPublicBoard(store,platform,rawBoard,boardOptions,queryAt);
    if(sort==='1h'){const asOf=board.reading_bounds?.end_at||board.observed_at,at=Date.parse(asOf),age=Number.isFinite(at)?Math.max(0,(clock()-at)/1000):null;board.freshness={as_of:asOf,age_seconds:age,stale:age!==null&&age>600,label:age!==null&&age>600?'上次观测：数据已超过10分钟，非当前实时':'最近已保存观测',source_statistics_updated_at:null};}
   return json({...board,source:sourceById(platform),health:await store.sourceHealth(platform,clock()),recent:await store.recent(platform,clock())});
  }
  if(path==='/api/owned/job'){
   const id=url.searchParams.get('id')||'';if(id.length>100)return json({detail:'任务身份无效'},400);
   const job=await store.get('own:job:'+id);return job?json({job:publicJob(job)}):json({detail:'任务不存在'},404);
  }
  if(path==='/api/owned/calendar'){
    const platform=url.searchParams.get('platform')||'sceneweaver',timezone=url.searchParams.has('timezone')?url.searchParams.get('timezone'):CALENDAR_TIMEZONE,from=url.searchParams.has('from')?url.searchParams.get('from'):undefined,to=url.searchParams.has('to')?url.searchParams.get('to'):undefined;
    try{if(!sourceById(platform)||timezone!==CALENDAR_TIMEZONE||[...url.searchParams.keys()].some(key=>!['platform','from','to','timezone'].includes(key)||url.searchParams.getAll(key).length!==1))throw Error();if((from===undefined)!==(to===undefined))throw Error();if(from!==undefined)calendarMidnight(from);if(to!==undefined)calendarMidnight(to);if(from&&to&&(Date.parse(to)-Date.parse(from)<0||Date.parse(to)-Date.parse(from)>61*86400000))throw Error();}catch{return json({detail:'日历索引范围无效，每次最多62天'},400);}
    return json(await calendarAvailability(store,platform,{from,to,timezone,at:clock()}));
   }
   if(path==='/api/owned/history'){
   const before=Number(url.searchParams.get('before')||Number.MAX_SAFE_INTEGER),beforeId=url.searchParams.get('before_id'),limit=Number(url.searchParams.get('limit')||80),platform=url.searchParams.get('platform')||'reelshort';
   if(!sourceById(platform)||!Number.isSafeInteger(before)||!Number.isInteger(limit)||limit<1||limit>200||(beforeId!==null&&(!/^[a-zA-Z0-9_:-]{1,100}$/.test(beforeId)||!url.searchParams.has('before')))||[...url.searchParams.keys()].some(key=>!['platform','before','before_id','limit'].includes(key)||url.searchParams.getAll(key).length!==1))return json({detail:'历史范围无效'},400);
   return json({observations:await readRetainedHistory(store,platform,before,limit,clock(),beforeId),retention:retentionWindow(clock())});
  }
  if(path==='/api/owned/scheduler')return json(await scheduleStatus(store,options.localRuntime?'local':'cloud',clock()));
  if(path==='/api/owned/storage'){
   const summary=await store.db.prepare('SELECT COUNT(*) AS records,COALESCE(SUM(length(CAST(value AS BLOB))),0) AS stored_json_bytes FROM ranking_state').bind().first(),local=await options.storageStatus?.();
    return json({...summary,...local,backup_limit_bytes:2147483648,storage_version:9,retention:'保留历史；不自动删除，容量有限。定期离线备份。',capacity_attention:Math.max(summary.stored_json_bytes,local?.database_file_bytes||0)>1610612736});
  }
  if(path==='/api/owned/contract')return json({version:9,durable_detail_pass_max_seconds:1200,source_request_budget:{hour:5000,day:90000},durable_catalog_sources:['goodshort','dramabox'],sources:SOURCES,source_policy:'官方直接采集，第三方榜不参与更新',create_job:{path:'/api/owned/jobs',method:'POST',body:{platform:'all',mode:'manual'},platform_values:['all',...SOURCES.filter(s=>s.enabled).map(s=>s.id)]},read_job:'/api/owned/job?id={job.id}',resume_job:{path:'/api/owned/resume',method:'POST',body:{job_id:'返回的准确任务ID'}},read_board:'/api/owned/board?platform={source.id}&sort=day&date=YYYY-MM-DD&timezone=America/New_York',sorts:['day','week','1h','24h','168h','cumulative'],calendar:{policy:'calendar-boundary-sampled-v1',timezone:'America/New_York',week_start:'monday',sample_window_minutes:10,history_index:'/api/owned/calendar',official_calendar_exact:false,rolling_legacy_preserved:true},service_header:'X-Ranking-Service-Authorization',native_legacy_schedule_retired:true,writer_access:'平台站长或单独服务写入授权；本机仅127.0.0.1',interval_baselines:'1h±10分钟/24h±30分钟/168h±60分钟分别按同来源同字段同语义版本与实际字段读取时点；缩写和未公开指标均禁增量；缺失为null',catalogue_checkpoint_max_seconds:300,analysis_version:'official-evidence-rules-v2',analysis_basis:'所选观测绑定的官方简介或摘要；不代表逐集观片',source_health:'最近成功数据时间与最近尝试状态分别返回',ranking_scope:'rank_eligible=false仅发现，不进入榜单或增长基线',storage:{version:9,logical_schema_version:7,bounded_values:true,read_only_get:true,optional_derived_rankings:true,legacy_full_snapshots_readable:true,immutable_content_refs:true,immutable_evidence_sets:true,public_history:'metadata_only',recent_index_limit:80},local_backup:{mode:'offline_sqlite_backup',max_bytes:2147483648,manifest_required:true,active_writer_refused:true,previous_database_preserved:true}});
  return json({detail:'接口不存在'},404);
 }catch(error){console.error('Owned ranking:',cleanError(error));return json({detail:'独立榜单暂时无法读取，成功历史已保留'},503);}
}

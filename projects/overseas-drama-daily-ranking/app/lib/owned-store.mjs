import {identity,formatOwnedCount} from './source-adapters.mjs';
import {referenceTitle} from './owned-titles.mjs';
import {analyzeWork} from './owned-analysis.mjs';
const stableCounter=row=>{const {identity_read_at,...sourceFields}=row.source_fields||{};return [row.id,row.original_title,row.language,row.episodes,row.tags,row.book_type,row.content_kind,row.counter,row.collection,row.native_positions,row.native_rank,row.rank_eligible,sourceFields,row.alternate_source_displays?.map(({source_read_at,...evidence})=>evidence)];};
const hash=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(value))))).map(v=>v.toString(16).padStart(2,'0')).join('');
export function observedGrowth(row,observations,snapshots,at,hours){
 if(row.counter.growth_supported===false||row.counter.precision!=='public_integer'||!Number.isSafeInteger(row.counter.value))return {value:null,reason:row.counter.precision==='display_rounded'?'官网仅公开约值，不计算小时或日增长':'官网未公开可比整数计数',baseline_at:null};
 const target=at-hours*3600000,tolerance=hours===1?10*60000:30*60000;
 const timeOf=o=>o.row_times?.[identity(row)]?Date.parse(o.row_times[identity(row)]):o.at_ms;
 const candidates=observations.filter(o=>timeOf(o)<=at&&Math.abs(timeOf(o)-target)<=tolerance).sort((a,b)=>Math.abs(timeOf(a)-target)-Math.abs(timeOf(b)-target)||timeOf(b)-timeOf(a));
 for(const observation of candidates){
  const baseline=snapshots.get(observation.snapshot_id)?.rows.find(r=>r.id===identity(row));
  if(!baseline||baseline.rank_eligible===false)continue;
  if(baseline.counter.field!==row.counter.field||baseline.counter.semantic_version!==row.counter.semantic_version||baseline.counter.precision!==row.counter.precision)continue;
  if(row.counter.precision!=='public_integer')return {value:null,reason:'来源精度不足',baseline_at:null};
  const baseline_ms=timeOf(observation),baseline_at=observation.row_times?.[identity(row)]||observation.observed_at;
  if(baseline_ms>=at)return {value:null,reason:'需要两个独立观测时点',baseline_at:null};
  const value=row.counter.value-baseline.counter.value;
  if(value<0)return {value:null,reason:'来源计数回退，等待核对',baseline_at};
  return {value,reason:null,baseline_at,window_hours:(at-baseline_ms)/3600000,scope:'公开字段观测变化'};
 }
 return {value:null,reason:hours===1?'尚无可比的一小时基线':'尚无可比的24小时基线',baseline_at:null};
}
export class OwnedStore{
 constructor(binding){if(!binding)throw new Error('独立榜单数据库尚未就绪');this.db=binding;}
 statement(key,value,ignore=false){return this.db.prepare('INSERT '+(ignore?'OR IGNORE ':'')+'INTO ranking_state(key,value) VALUES(?,?)'+(ignore?'':' ON CONFLICT(key) DO UPDATE SET value=excluded.value')).bind(key,JSON.stringify(value));}
 async get(key){const row=await this.db.prepare('SELECT value FROM ranking_state WHERE key=?').bind(key).first();return row?JSON.parse(row.value):null;}
 async set(key,value){return this.statement(key,value).run();}
 async multi(keys){const found=new Map();for(let offset=0;offset<keys.length;offset+=80){const part=keys.slice(offset,offset+80);const rows=(await this.db.prepare('SELECT key,value FROM ranking_state WHERE key IN ('+part.map(()=>'?').join(',')+')').bind(...part).all()).results;for(const row of rows)found.set(row.key,JSON.parse(row.value));}return found;}
 async observations(platform){return (await this.get('own:observations:'+platform))||[];}
 async evidenceBatch(rows,at){
  const refs={},statements=[];
  for(const row of rows){const evidence={platform:row.platform,work_id:row.work_id,id:row.id,original_title:row.original_title,language:row.language,source_url:row.source_url,synopsis:typeof row.synopsis==='string'?row.synopsis:'',evidence_scope:row.evidence_scope||'official_synopsis',tags:row.tags||[]},fingerprint=await hash(evidence),id=row.id+':'+fingerprint.slice(0,24);refs[row.id]=id;statements.push(this.statement('own:evidence:'+id,{...evidence,evidence_id:id,evidence_hash:fingerprint,first_observed_at:at},true));}
  return {refs,statements};
 }
 async attempt(job,at=Date.now()){
  if(job.platform==='all')return;
  const value={job_id:job.id,started_at:job.started_at,updated_at:new Date(at).toISOString(),status:job.status,stage:job.stage,error:job.error||null};
  await this.db.prepare("INSERT INTO ranking_state(key,value) SELECT ?,? WHERE EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND value=?) AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.token')=?) ON CONFLICT(key) DO UPDATE SET value=excluded.value").bind('own:attempt:'+job.platform,JSON.stringify(value),'own:active:'+job.platform,JSON.stringify(job.id),'own:lease:'+job.platform,job.token).run();
 }
 async sourceHealth(platform,at=Date.now()){
  const meta=await this.get('own:meta:'+platform),attempt=await this.get('own:attempt:'+platform);
  const job=attempt?.job_id?await this.get('own:job:'+attempt.job_id):null,last=attempt?{...attempt,status:job?.status||attempt.status,stage:job?.stage||attempt.stage,error:job?.error||attempt.error,updated_at:job?.completed_at||job?.updated_at||attempt.updated_at}:null;
  return {last_success_at:meta?.last_success_at||null,last_attempt:last,retained_success:!!meta?.last_success_at&&(last?.status==='failed'||meta.last_status==='failed'),cache_age_seconds:meta?.last_success_at?Math.max(0,Math.round((at-Date.parse(meta.last_success_at))/1000)):null,coverage:meta?.coverage||null,source_version:meta?.current_snapshot_id||null};
 }
 async seedInitial(catalog,observed_at,entries,last_attempt=null){
  const rows=catalog.rows.slice().sort((a,b)=>a.id.localeCompare(b.id)),fingerprint=await hash(rows.map(stableCounter)),snapshot_id=catalog.platform+':'+fingerprint.slice(0,24);
  const snapshot={...catalog,rows,id:snapshot_id,fingerprint,first_captured_at:observed_at},observation={id:'seed:'+snapshot_id,platform:catalog.platform,snapshot_id,observed_at,at_ms:Date.parse(observed_at),candidate_count:rows.length,unchanged:false,row_times:Object.fromEntries(rows.filter(r=>r.source_read_at).map(r=>[r.id,r.source_read_at]))};
  const pool=Object.fromEntries(rows.map(r=>[r.id,{...r,first_seen_at:observed_at,last_seen_at:observed_at}]));
  const evidence=await this.evidenceBatch(rows,observed_at);observation.evidence_refs=evidence.refs;
  await this.db.batch([
   ...evidence.statements,
   this.statement('own:snapshot:'+snapshot_id,snapshot,true),this.statement('own:observations:'+catalog.platform,[observation],true),this.statement('own:observation:'+catalog.platform+':'+observation.id,observation,true),this.statement('own:catalog:'+catalog.platform,pool,true),
   this.statement('own:meta:'+catalog.platform,{platform:catalog.platform,last_success_at:observed_at,current_snapshot_id:snapshot_id,current_observation_id:observation.id,candidate_count:rows.length,known_work_count:rows.length,coverage:catalog.coverage,last_status:'success',last_error:null},true),
   ...entries.map(({row,entry})=>this.statement('own:link:'+row.id,entry,true)),...(last_attempt?[this.statement('own:attempt:'+catalog.platform,last_attempt,true)]:[]),this.statement('own:seed:'+catalog.platform,{ready:true,real_source_at:observed_at},true),...(catalog.platform==='reelshort'?[this.statement('own:seed:v4',{ready:true,real_source_at:observed_at},true)]:[])
  ]);
 }
 async capture(catalog,at=Date.now()){
  if(!catalog.coverage?.read_complete||catalog.rows.length<20)throw new Error('采集范围不完整，保留旧版');
  const rows=catalog.rows.slice().sort((a,b)=>a.id.localeCompare(b.id));
  const fingerprint=await hash(rows.map(stableCounter)),snapshot_id=catalog.platform+':'+fingerprint.slice(0,24);
  const existing=await this.get('own:snapshot:'+snapshot_id),observations=await this.observations(catalog.platform),previous=observations[0],observed_at=new Date(at).toISOString();
  const snapshot={...catalog,rows,id:snapshot_id,fingerprint,first_captured_at:existing?.first_captured_at||observed_at};
  const observation={id:crypto.randomUUID(),platform:catalog.platform,snapshot_id,observed_at,at_ms:at,candidate_count:rows.length,unchanged:previous?.snapshot_id===snapshot_id,row_times:Object.fromEntries(rows.filter(r=>r.source_read_at).map(r=>[r.id,r.source_read_at]))};
  const evidence=await this.evidenceBatch(rows,observed_at);observation.evidence_refs=evidence.refs;
  // Content may be reused; observed_at always represents this real successful read.
  const retained=[observation,...observations].filter(o=>at-o.at_ms<=15*86400000).slice(0,1500);
  if(!await this.get('own:archive:migrated:'+catalog.platform)){
   for(let offset=0;offset<observations.length;offset+=50)await this.db.batch(observations.slice(offset,offset+50).map(o=>this.statement('own:observation:'+catalog.platform+':'+o.id,o,true)));
   await this.set('own:archive:migrated:'+catalog.platform,{ready:true});
  }
  const pool=(await this.get('own:catalog:'+catalog.platform))||{},nextPool={...pool};
  for(const row of rows)nextPool[row.id]={...row,last_seen_at:observed_at,first_seen_at:pool[row.id]?.first_seen_at||observed_at};
  await this.db.batch([...evidence.statements,this.statement('own:snapshot:'+snapshot_id,snapshot,true),this.statement('own:observation:'+catalog.platform+':'+observation.id,observation,true),this.statement('own:observations:'+catalog.platform,retained),this.statement('own:catalog:'+catalog.platform,nextPool),this.statement('own:meta:'+catalog.platform,{platform:catalog.platform,last_success_at:observed_at,current_snapshot_id:snapshot_id,current_observation_id:observation.id,candidate_count:rows.length,known_work_count:Object.keys(nextPool).length,coverage:catalog.coverage,last_status:'success',last_error:null})]);
  return {observation,snapshot,reused_content:!!existing};
 }
 async links(rows){return this.multi(rows.map(r=>'own:link:'+r.id));}
 async saveLinks(entries){if(entries.length)await this.db.batch(entries.map(({row,entry})=>this.statement('own:link:'+row.id,entry)));}
 async saveLinksOwned(job,entries,at=Date.now()){
  const conditions={lease_key:'own:lease:'+job.platform,active_key:'own:active:'+job.platform};
  const statements=entries.map(({row,entry})=>this.db.prepare("INSERT INTO ranking_state(key,value) SELECT ?,? WHERE EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.token')=? AND json_extract(value,'$.until')>?) AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND value=?) ON CONFLICT(key) DO UPDATE SET value=excluded.value").bind('own:link:'+row.id,JSON.stringify(entry),conditions.lease_key,job.token,at,conditions.active_key,JSON.stringify(job.id)));
  const results=entries.length?await this.db.batch(statements):[];
  if(results.some(result=>result.meta?.changes===0))throw new Error('任务写入权已过期，未覆盖新缓存');
 }
 async fail(platform,message,at=Date.now()){const current=await this.get('own:meta:'+platform)||{platform};await this.set('own:meta:'+platform,{...current,last_status:'failed',last_error:String(message).slice(0,200),last_attempt_at:new Date(at).toISOString()});}
 async board(platform,{sort='cumulative',search='',language='all',limit=20,observationId=null}={}){
  const meta=await this.get('own:meta:'+platform),observations=await this.observations(platform);
  const current=observationId?(observations.find(o=>o.id===observationId)||await this.get('own:observation:'+platform+':'+observationId)):observations[0];
  if(observationId&&!current)throw new Error('指定的观测记录不存在');
  if(!current)return {platform,meta:meta||null,rows:[],observed_at:null,coverage:null,history:[],candidate_count:0,eligible_count:0,sort,baseline_status:'等待首次采集'};
  const snapshot=await this.get('own:snapshot:'+current.snapshot_id);
  if(!snapshot)throw new Error('观测内容缺失');
  const invalid=await this.get('own:invalid:'+snapshot.id);
  if(invalid)return {platform,meta,rows:[],observed_at:current.observed_at,observation_id:current.id,history:await this.history(platform),candidate_count:0,eligible_count:0,filtered_count:0,verified_link_count:0,sort,coverage:snapshot.coverage,metric:snapshot.metric,baseline_status:'这份测试榜已撤回：'+invalid.reason,invalid_reason:invalid.reason};
  const comparable=new Map(observations.map(o=>[o.id,o])),wanted=[current.snapshot_id];
  for(const hours of [1,24]){const tolerance=(hours===1?10*60000:30*60000)+10*60000,target=current.at_ms-hours*3600000;const archived=(await this.db.prepare("SELECT value FROM ranking_state WHERE key LIKE ? AND json_extract(value,'$.at_ms') BETWEEN ? AND ?").bind('own:observation:'+platform+':%',target-tolerance,target+tolerance).all()).results;for(const r of archived){const o=JSON.parse(r.value);comparable.set(o.id,o);}for(const o of [...comparable.values()].filter(o=>Math.abs(o.at_ms-target)<=tolerance))wanted.push(o.snapshot_id);}
  const ids=[...new Set(wanted)],values=await this.multi(ids.map(id=>'own:snapshot:'+id)),invalidBaselines=await this.multi(ids.map(id=>'own:invalid:'+id)),snapshots=new Map([...values].filter(([,value])=>!invalidBaselines.has('own:invalid:'+value.id)).map(([key,value])=>[key.slice('own:snapshot:'.length),value]));
  const linkValues=await this.links(snapshot.rows);
  const evidenceValues=await this.multi([...new Set(Object.values(current.evidence_refs||{}))].map(id=>'own:evidence:'+id));
  const decorated=snapshot.rows.map(row=>{const evidence=evidenceValues.get('own:evidence:'+current.evidence_refs?.[row.id]),content=evidence?.id===row.id&&evidence.original_title===row.original_title&&evidence.language===row.language?{...row,synopsis:evidence.synopsis,tags:evidence.tags,source_url:evidence.source_url,evidence_scope:evidence.evidence_scope,evidence_id:evidence.evidence_id,evidence_observed_at:current.row_times?.[row.id]||current.observed_at}:{...row,evidence_id:null,evidence_observed_at:snapshot.first_captured_at,evidence_legacy:true};const link=linkValues.get('own:link:'+row.id),same=link?.original_title===row.original_title&&link?.language===row.language&&link?.work_id===row.work_id,source_read_at=current.row_times?.[row.id]||current.observed_at,rowAt=Date.parse(source_read_at);return {...content,...referenceTitle(row),source_read_at,growth_1h:observedGrowth(row,[...comparable.values()],snapshots,rowAt,1),growth_24h:observedGrowth(row,[...comparable.values()],snapshots,rowAt,24),entry:same?link:null,total_display:row.counter.precision==='display_rounded'?row.counter.raw_display+'（约）':formatOwnedCount(row.counter.value),collection_display:formatOwnedCount(row.collection.value)};});
  const ranked=decorated.filter(row=>row.rank_eligible!==false);
  const filtered=ranked.filter(row=>(language==='all'||row.language===language)&&(!search||[row.title_zh,row.original_title,...row.tags].filter(Boolean).join(' ').toLowerCase().includes(search.toLowerCase())));
  const key=sort==='1h'?'growth_1h':sort==='24h'?'growth_24h':null;
  const eligible=key?filtered.filter(row=>row[key].value!==null):filtered;
  const native=snapshot.metric?.ranking_mode==='native';
  eligible.sort((a,b)=>(key?b[key].value-a[key].value:native?a.native_rank-b.native_rank:b.counter.value-a.counter.value)||a.id.localeCompare(b.id));
  const rows=eligible.slice(0,Math.max(1,Math.min(200,limit))).map((row,i)=>({...row,analysis:analyzeWork(row),rank:i+1,display_tied:!key&&!native&&row.counter.precision==='display_rounded'&&eligible.some(other=>other.id!==row.id&&other.counter.value===row.counter.value),sort_value:key?row[key].value:native?row.native_rank:row.counter.value,sort_display:key?formatOwnedCount(row[key].value):native?'#'+row.native_rank:row.total_display}));
  return {platform,meta,observed_at:current.observed_at,observation_id:current.id,rows,sort,candidate_count:ranked.length,discovery_candidate_count:snapshot.rows.length,filtered_count:filtered.length,eligible_count:eligible.length,verified_link_count:rows.filter(r=>r.entry?.status==='verified').length,coverage:snapshot.coverage,metric:snapshot.metric,languages:[...new Set(snapshot.rows.map(r=>r.language))],history:await this.history(platform),baseline_status:key&&filtered.length>0&&eligible.length===0?(snapshot.metric?.growth_supported===false?'该来源未公开可比计数，暂不提供变化榜':sort==='1h'?'一小时基线正在积累':'24小时基线正在积累'):null,content_fingerprint:snapshot.fingerprint,source_updated_at:null};
 }
 async recent(platform,at=Date.now()){
  const within=(await this.observations(platform)).filter(o=>o.at_ms>=at-3600000&&o.at_ms<=at),invalid=await this.multi([...new Set(within.map(o=>'own:invalid:'+o.snapshot_id))]),observations=within.filter(o=>!invalid.has('own:invalid:'+o.snapshot_id));
  return {observations:observations.slice(0,40),successful_reads:observations.length,window_start:new Date(at-3600000).toISOString(),window_end:new Date(at).toISOString()};
 }
 async history(platform,before=Number.MAX_SAFE_INTEGER,limit=80){const archived=(await this.db.prepare("SELECT value FROM ranking_state WHERE key LIKE ? AND json_extract(value,'$.at_ms')<? ORDER BY json_extract(value,'$.at_ms') DESC LIMIT ?").bind('own:observation:'+platform+':%',before,limit).all()).results.map(r=>JSON.parse(r.value));const recent=(await this.observations(platform)).filter(o=>o.at_ms<before),rows=[...new Map([...archived,...recent].map(o=>[o.id,o])).values()].sort((a,b)=>b.at_ms-a.at_ms).slice(0,limit),invalid=await this.multi([...new Set(rows.map(r=>'own:invalid:'+r.snapshot_id))]);return rows.map(r=>({...r,...(invalid.has('own:invalid:'+r.snapshot_id)?{invalid_reason:invalid.get('own:invalid:'+r.snapshot_id).reason}:{})}));}
 async acquire(platform,at=Date.now(),duration=120000){
  const token=crypto.randomUUID(),key='own:lease:'+platform;
  const result=await this.db.prepare("INSERT INTO ranking_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value WHERE json_extract(ranking_state.value,'$.until')<=?").bind(key,JSON.stringify({token,until:at+duration}),at).run();
  return result.meta?.changes===0?null:token;
 }
 async release(platform,token,at=Date.now()){await this.db.prepare("UPDATE ranking_state SET value=? WHERE key=? AND json_extract(value,'$.token')=?").bind(JSON.stringify({token,until:at+20000}),'own:lease:'+platform,token).run();}
 async renew(platform,token,at=Date.now()){const result=await this.db.prepare("UPDATE ranking_state SET value=? WHERE key=? AND json_extract(value,'$.token')=?").bind(JSON.stringify({token,until:at+120000}),'own:lease:'+platform,token).run();return result.meta?.changes>0;}
 async claimJob(job,at=Date.now()){
  if(await this.get('own:active:'+job.platform)!==job.id||!await this.renew(job.platform,job.token,at))return false;
  const next={...job,status:'running',updated_at:new Date(at).toISOString()};
  const result=await this.db.prepare("UPDATE ranking_state SET value=? WHERE key=? AND json_extract(value,'$.status') IN ('partial','queued')").bind(JSON.stringify(next),'own:job:'+job.id).run();
  if(result.meta?.changes>0){Object.assign(job,next);return true;}return false;
 }
 async claimResume(job,at=Date.now()){return this.claimJob(job,at);}
 async retireInactiveJob(job,at=Date.now()){
  const lease=await this.get('own:lease:'+job.platform),active=await this.get('own:active:'+job.platform);
  if(lease?.token===job.token&&active===job.id&&(job.status!=='running'||lease.until>at))return job;
  const next={...job,status:'failed',error:'采集进程已失活或被替代，本轮保留成功版',completed_at:new Date(at).toISOString()},retiredToken=crypto.randomUUID();
  // The expired writer loses its token atomically; late network replies cannot renew it.
  const results=await this.db.batch([
   this.db.prepare("UPDATE ranking_state SET value=? WHERE key=? AND json_extract(value,'$.status') IN ('queued','running','partial') AND (NOT EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND value=?) OR NOT EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.token')=?) OR (json_extract(value,'$.status')='running' AND NOT EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.token')=? AND json_extract(value,'$.until')>?)))").bind(JSON.stringify(next),'own:job:'+job.id,'own:active:'+job.platform,JSON.stringify(job.id),'own:lease:'+job.platform,job.token,'own:lease:'+job.platform,job.token,at),
   this.db.prepare("UPDATE ranking_state SET value=? WHERE key=? AND json_extract(value,'$.token')=? AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.status')='failed')").bind(JSON.stringify({token:retiredToken,until:at+20000}),'own:lease:'+job.platform,job.token,'own:job:'+job.id),
   this.db.prepare("UPDATE ranking_state SET value='null' WHERE key=? AND value=? AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.status')='failed')").bind('own:active:'+job.platform,JSON.stringify(job.id),'own:job:'+job.id)
  ]);
  return results[0].meta?.changes>0?next:await this.get('own:job:'+job.id)||job;
 }
 async finish(job,at=Date.now()){
  await this.db.prepare('UPDATE ranking_state SET value=? WHERE key=? AND value=?').bind('null','own:active:'+job.platform,JSON.stringify(job.id)).run();
  await this.release(job.platform,job.token,at);
 }
}

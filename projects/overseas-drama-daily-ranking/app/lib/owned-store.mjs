import {identity,formatOwnedCount} from './source-adapters.mjs';
import {referenceTitle} from './owned-titles.mjs';
import {analyzeWork} from './owned-analysis.mjs';
export const stableCounter=row=>{const {identity_read_at,...sourceFields}=row.source_fields||{};return [row.id,row.original_title,row.language,row.episodes,row.tags,row.book_type,row.content_kind,row.counter,row.collection,row.native_positions,row.native_rank,row.rank_eligible,sourceFields,row.alternate_source_displays?.map(({source_read_at,...evidence})=>evidence)];};
const hash=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(value))))).map(v=>v.toString(16).padStart(2,'0')).join('');
export const savedContentCore=body=>{if(body.encoding!==undefined&&body.encoding!=='count-fields-v1')throw new Error('未知作品内容编码');return body.encoding==='count-fields-v1'?{encoding:body.encoding,row:body.row,counter_keys:body.counter_keys,collection_keys:body.collection_keys}:body.row;};
export function restoreCountFields(template,keys,value,display){if(!Array.isArray(keys)||new Set(keys).size!==keys.length||!keys.includes('value')||keys.some(k=>typeof k!=='string'))throw new Error('计数字段顺序定义无效');return Object.fromEntries(keys.map(key=>[key,key==='value'?value:key==='raw_display'?display:template[key]]));}
export function restoreIndexedRow(body,state){if(Object.keys(state).some(k=>!['counter_value','counter_display','collection_value','collection_display','source_fields','alternate_source_displays'].includes(k)))throw new Error('计数状态含未知字段');return {...structuredClone(body.row),counter:restoreCountFields(body.row.counter,body.counter_keys,state.counter_value,state.counter_display),collection:restoreCountFields(body.row.collection,body.collection_keys,state.collection_value,state.collection_display),source_fields:structuredClone(state.source_fields),alternate_source_displays:structuredClone(state.alternate_source_displays)};}
export const growthWindows={1:{tolerance:10*60000,label:'一小时'},24:{tolerance:30*60000,label:'24小时'},168:{tolerance:60*60000,label:'七天'}};
export function validateObservationClocks(observation,refs){
 const times=observation.row_times,ids=Object.keys(refs);
 if(!Number.isSafeInteger(observation.at_ms)||Date.parse(observation.observed_at)!==observation.at_ms||!times||Array.isArray(times)||typeof times!=='object'||Object.keys(times).length!==ids.length||ids.some(id=>typeof times[id]!=='string'||!Number.isFinite(Date.parse(times[id]))))throw new Error('观测字段读取时间缺失或无效');
 const clockValues=ids.map(id=>Date.parse(times[id]));if(observation.row_time_min_ms!==undefined&&observation.row_time_min_ms!==Math.min(...clockValues)||observation.row_time_max_ms!==undefined&&observation.row_time_max_ms!==Math.max(...clockValues))throw new Error('观测字段读取时间边界不一致');
 if(observation.reading_schema!==undefined&&observation.reading_schema!=='official-record-v1')throw new Error('未知字段读取证据格式');
 if(observation.reading_schema==='official-record-v1'){
  const traces=observation.read_traces;if(!traces||Object.keys(traces).length!==ids.length)throw new Error('逐作品读取证据缺失');
  for(const id of ids){const t=traces[id],a=Date.parse(t?.request_started_at),b=Date.parse(t?.response_headers_received_at),c=Date.parse(t?.response_completed_at);if(!t||!Number.isFinite(a)||!Number.isFinite(b)||!Number.isFinite(c)||a>b||b>c||c>observation.at_ms||t.response_completed_at!==times[id]||!/^https:\/\//.test(t.source_url)||!/^[a-f0-9]{64}$/.test(t.response_sha256)||!Number.isSafeInteger(t.bytes)||t.bytes<0||t.statistics_updated_at!==null)throw new Error('逐作品读取时钟、出处或哈希证据无效');}
 }
}
function readingTimes(rows){const row_times=Object.fromEntries(rows.filter(r=>r.source_read_at).map(r=>[r.id,r.source_read_at])),values=Object.values(row_times).map(Date.parse);return {row_times,row_time_min_ms:values.length?Math.min(...values):null,row_time_max_ms:values.length?Math.max(...values):null,...(rows.some(r=>r.source_read_trace)?{reading_schema:'official-record-v1',read_traces:Object.fromEntries(rows.map(r=>[r.id,r.source_read_trace]))}:{}),...(rows.some(r=>r.episode_metadata!==undefined)?{entry_metadata:Object.fromEntries(rows.map(r=>[r.id,r.episode_metadata??null]))}:{})};}
export function observationView(o){return {id:o.id,platform:o.platform,snapshot_id:o.snapshot_id,observed_at:o.observed_at,at_ms:o.at_ms,candidate_count:o.candidate_count,unchanged:!!o.unchanged,...(o.invalid_reason?{invalid_reason:o.invalid_reason}:{})};}
const observationIndex=o=>({...observationView(o),index_only:true});
export function observedGrowth(row,observations,snapshots,at,hours){
 if(row.counter.growth_supported===false||row.counter.precision!=='public_integer'||!Number.isSafeInteger(row.counter.value)||row.counter.value<0)return {value:null,reason:row.counter.precision==='display_rounded'?'官网仅公开约值，不计算小时或日增长':'官网未公开可比整数计数',baseline_at:null};
 const target=at-hours*3600000,tolerance=growthWindows[hours]?.tolerance;
 if(!Number.isFinite(at)||!Number.isFinite(tolerance))return {value:null,reason:'字段读取时间或比较窗口无效',baseline_at:null};
 const timeOf=o=>o.row_times?.[identity(row)]?Date.parse(o.row_times[identity(row)]):o.storage_version===7?NaN:o.at_ms;
 const candidates=observations.filter(o=>timeOf(o)<=at&&Math.abs(timeOf(o)-target)<=tolerance).sort((a,b)=>Math.abs(timeOf(a)-target)-Math.abs(timeOf(b)-target)||timeOf(b)-timeOf(a));
 for(const observation of candidates){
  const snapshot=snapshots.get(observation.snapshot_id),baseline=snapshot?.rows_by_id?snapshot.rows_by_id.get(identity(row)):snapshot?.rows.find(r=>r.id===identity(row));
  if(!baseline||baseline.rank_eligible===false)continue;
  if(baseline.counter.growth_supported===false||!Number.isSafeInteger(baseline.counter.value)||baseline.counter.value<0)continue;
  if(baseline.counter.field!==row.counter.field||baseline.counter.semantic_version!==row.counter.semantic_version||baseline.counter.precision!==row.counter.precision)continue;
  if(row.counter.precision!=='public_integer')return {value:null,reason:'来源精度不足',baseline_at:null};
  const baseline_ms=timeOf(observation),baseline_at=observation.row_times?.[identity(row)]||observation.observed_at;
  if(baseline_ms>=at)return {value:null,reason:'需要两个独立观测时点',baseline_at:null};
  const value=row.counter.value-baseline.counter.value;
  const baseline_refs={baseline_observation_id:observation.id||null,baseline_snapshot_id:observation.snapshot_id,baseline_value:baseline.counter.value};
  if(value<0)return {value:null,reason:'来源计数回退，等待核对',baseline_at,...baseline_refs};
  return {value,reason:null,baseline_at,...baseline_refs,window_hours:(at-baseline_ms)/3600000,scope:'公开字段观测变化'};
 }
 return {value:null,reason:'尚无可比的'+growthWindows[hours].label+'基线',baseline_at:null};
}
export class OwnedStore{
 constructor(binding){if(!binding)throw new Error('独立榜单数据库尚未就绪');this.db=binding;}
 statement(key,value,ignore=false,owner=null,at=Date.now()){
  if(owner)return this.db.prepare('INSERT '+(ignore?'OR IGNORE ':'')+"INTO ranking_state(key,value) SELECT ?,? WHERE EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.token')=? AND json_extract(value,'$.until')>?) AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND value=?)"+(owner.mode==='scheduled'?" AND EXISTS (SELECT 1 FROM ranking_state WHERE key='own:official:schedule' AND json_extract(value,'$.enabled')=1)":'')+(owner.pass_generation?" AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.generation')=?)":'')+(ignore?'':' ON CONFLICT(key) DO UPDATE SET value=excluded.value')).bind(key,JSON.stringify(value),'own:lease:'+owner.platform,owner.token,at,'own:active:'+owner.platform,JSON.stringify(owner.id),...(owner.pass_generation?['own:catalog-pass:'+owner.platform,owner.pass_generation]:[]));
  return this.db.prepare('INSERT '+(ignore?'OR IGNORE ':'')+'INTO ranking_state(key,value) VALUES(?,?)'+(ignore?'':' ON CONFLICT(key) DO UPDATE SET value=excluded.value')).bind(key,JSON.stringify(value));
 }
 async raw(key){const row=await this.db.prepare('SELECT value FROM ranking_state WHERE key=?').bind(key).first();return row?JSON.parse(row.value):null;}
 async get(key){return this.decode(key,await this.raw(key));}
 async set(key,value){return this.statement(key,value).run();}
 async updateJob(job,at=Date.now()){return this.statement('own:job:'+job.id,job,false,job,at).run();}
 async saveCatalogPass(job,pass,records,expectedGeneration,at=Date.now()){
  if(pass.platform!==job.platform||pass.version!==8||typeof pass.generation!=='string')throw new Error('持久目录来源或代际无效');
  const previous=await this.raw('own:catalog-pass:'+job.platform),discard=previous?.measurement&&previous.measurement.id!==pass.measurement?.id&&!previous.measurement.archive_observation_id?previous.measurement.id:null;
  const baseOwner={...job};delete baseOwner.pass_generation;const owner=expectedGeneration?{...baseOwner,pass_generation:expectedGeneration}:baseOwner;
  const statements=records.map(record=>{if(!record.key.startsWith('own:catalog-pass-row:'+job.platform+':')&&!record.key.startsWith('own:discovery-pass:'+job.platform+':'))throw new Error('持久采集行写入越界');return this.statement(record.key,record.value,!!record.ignore,owner,at);});
  statements.push(this.statement('own:catalog-pass:'+job.platform,pass,false,owner,at));
  const results=await this.db.batch(statements);if(results.at(-1).meta?.changes===0||records.some((record,i)=>!record.ignore&&results[i].meta?.changes===0))throw new Error('持久采集写入权或代际已失效');
  job.pass_generation=pass.generation;await this.updateJob(job,at);
  if(discard)await this.db.prepare("DELETE FROM ranking_state WHERE key>=? AND key<? AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.generation')=? AND (json_extract(value,'$.measurement.id') IS NULL OR json_extract(value,'$.measurement.id')!=?)) AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.token')=? AND json_extract(value,'$.until')>?)").bind('own:catalog-pass-row:'+job.platform+':'+discard+':','own:catalog-pass-row:'+job.platform+':'+discard+':\uffff','own:catalog-pass:'+job.platform,pass.generation,discard,'own:lease:'+job.platform,job.token,at).run();
 }
 async claimedWriter(job,at=Date.now()){const lease=await this.get('own:lease:'+job.platform),active=await this.get('own:active:'+job.platform);return active===job.id&&lease?.token===job.token&&lease.until>at&&(!job.pass_generation||(await this.raw('own:catalog-pass:'+job.platform))?.generation===job.pass_generation);}
 async archiveCatalogPass(job,observation,at=Date.now()){
  const pass=await this.raw('own:catalog-pass:'+job.platform);if(pass?.generation!==job.pass_generation||!pass.measurement?.completed_at)throw new Error('持久采集封存代际失效');
  pass.measurement.archive_observation_id=observation.id;pass.measurement.archive_snapshot_id=observation.snapshot_id;
  const results=await this.db.batch([this.statement('own:catalog-pass:'+job.platform,pass,false,job,at),this.db.prepare("DELETE FROM ranking_state WHERE key>=? AND key<? AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.generation')=? AND json_extract(value,'$.measurement.archive_observation_id')=?) AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.token')=? AND json_extract(value,'$.until')>?)").bind('own:catalog-pass-row:'+job.platform+':'+pass.measurement.id+':','own:catalog-pass-row:'+job.platform+':'+pass.measurement.id+':\uffff','own:catalog-pass:'+job.platform,job.pass_generation,observation.id,'own:lease:'+job.platform,job.token,at)]);
  if(results[0].meta?.changes===0)throw new Error('持久采集封存写入权失效');
 }
 async multi(keys){const found=new Map();for(let offset=0;offset<keys.length;offset+=80){const part=keys.slice(offset,offset+80);const rows=(await this.db.prepare('SELECT key,value FROM ranking_state WHERE key IN ('+part.map(()=>'?').join(',')+')').bind(...part).all()).results;for(const row of rows)found.set(row.key,JSON.parse(row.value));}for(const [key,value]of found)found.set(key,await this.decode(key,value));return found;}
 async decode(key,value){
  if(!value)return value;if(value.storage_version!==undefined&&value.storage_version!==7)throw new Error('不支持的存储版本');if(value.storage_version!==7)return value;
  if(key.startsWith('own:snapshot:')){
   if(!Array.isArray(value.row_states)||value.row_count!==value.row_states.length)throw new Error('计数快照引用数量不一致');
   let refs;if(value.storage_encoding==='content-index-v1'){const index=await this.raw(value.content_index_ref);if(!index||index.platform!==value.platform||index.index_hash!==await hash(index.refs)||value.content_index_ref!=='own:content-index:'+value.platform+':'+index.index_hash||index.refs.length!==value.row_count)throw new Error('作品索引引用数量或哈希不一致');refs=index.refs;}else if(value.storage_encoding===undefined)refs=value.row_states.map(s=>s.content_ref);else throw new Error('未知快照存储编码');
   const bodies=await this.multi([...new Set(refs)]),rows=[];
   for(let i=0;i<value.row_states.length;i++){const state=value.row_states[i],ref=refs[i],body=bodies.get(ref);if(!body||body.row.platform!==value.platform||body.content_hash!==await hash(savedContentCore(body))||ref!=='own:content:'+value.platform+':'+body.content_hash)throw new Error('作品静态引用缺失或身份校验失败');if(value.storage_encoding==='content-index-v1'){if(body.encoding!=='count-fields-v1')throw new Error('作品字段编码不一致');rows.push(restoreIndexedRow(body,state));}else{if(body.row.id!==state.id)throw new Error('作品静态引用身份不一致');const {content_ref,id,...dynamic}=state;rows.push({...structuredClone(body.row),...structuredClone(dynamic),id});}}
   if(new Set(rows.map(r=>r.id)).size!==rows.length||value.row_identity_hash!==await hash(rows.map(r=>r.id))||rows.some(r=>identity(r)!==r.id)||value.fingerprint!==await hash(rows.map(stableCounter)))throw new Error('计数快照身份或计数内容不一致');
   const {row_states,...snapshot}=value;return {...snapshot,rows};
  }
  if(key.startsWith('own:observation:')){
   const set=await this.raw(value.evidence_set_ref);if(!set||set.evidence_set_hash!==await hash(set.refs)||value.evidence_set_ref!=='own:evidence-set:'+value.platform+':'+set.evidence_set_hash)throw new Error('观测原文引用缺失或校验失败');
   for(const [id,ref]of Object.entries(set.refs))if(!id.startsWith(value.platform+':')||!ref.startsWith(id+':'))throw new Error('原文引用作品身份不一致');
   validateObservationClocks(value,set.refs);
   const canonicalRangeRef='own:observation-range:'+value.platform+':'+value.id,range=await this.raw(canonicalRangeRef);
   if(value.range_ref||range){const core=range?{version:range.version,platform:range.platform,observation_id:range.observation_id,min_ms:range.min_ms,max_ms:range.max_ms,row_times_hash:range.row_times_hash}:null;if(!range||range.version!==8||range.platform!==value.platform||range.observation_id!==value.id||value.range_ref!==canonicalRangeRef||range.min_ms!==value.row_time_min_ms||range.max_ms!==value.row_time_max_ms||range.row_times_hash!==await hash(value.row_times)||range.hash!==await hash(core))throw new Error('观测时间索引引用或内容不一致');}
   return {...value,evidence_refs:structuredClone(set.refs)};
  }
  return value;
 }
 async packedSnapshot(snapshot,owner=null,at=Date.now()){
  const row_states=[],statements=[],refs=[];
  for(const row of snapshot.rows){const {counter,collection,source_fields,alternate_source_displays,source_read_at,source_read_trace,episode_metadata,synopsis,...rest}=row,{value:counter_value,raw_display:counter_display,...counterMeta}=counter,{value:collection_value,raw_display:collection_display,...collectionMeta}=collection,content={...rest,counter:counterMeta,collection:collectionMeta},core={encoding:'count-fields-v1',row:content,counter_keys:Object.keys(counter),collection_keys:Object.keys(collection)},content_hash=await hash(core),content_ref='own:content:'+snapshot.platform+':'+content_hash;refs.push(content_ref);
   statements.push(this.statement(content_ref,{storage_version:7,content_hash,...core},true,owner,at));
   const fields=source_fields?Object.fromEntries(Object.entries(source_fields).filter(([key])=>key!=='identity_read_at')):undefined;
   row_states.push({counter_value,counter_display,collection_value,collection_display,source_fields:fields,alternate_source_displays:alternate_source_displays?.map(({source_read_at,...display})=>display)});
  }
  const index_hash=await hash(refs),content_index_ref='own:content-index:'+snapshot.platform+':'+index_hash;statements.push(this.statement(content_index_ref,{storage_version:7,platform:snapshot.platform,index_hash,refs},true,owner,at));
  const {rows,...rest}=snapshot;return {value:{...rest,storage_version:7,storage_encoding:'content-index-v1',content_index_ref,row_count:rows.length,row_identity_hash:await hash(rows.map(r=>r.id)),row_states},statements};
 }
 async packedObservation(observation,refs,rows,owner=null,at=Date.now()){const evidence_set_hash=await hash(refs),key='own:evidence-set:'+observation.platform+':'+evidence_set_hash,{evidence_refs,...rest}=observation;
  validateObservationClocks(observation,refs);
  const range_ref='own:observation-range:'+observation.platform+':'+observation.id,range={version:8,platform:observation.platform,observation_id:observation.id,min_ms:observation.row_time_min_ms,max_ms:observation.row_time_max_ms,row_times_hash:await hash(observation.row_times)};
  return {value:{...rest,storage_version:7,evidence_set_ref:key,range_ref,identity_times:Object.fromEntries(rows.filter(r=>r.source_fields?.identity_read_at).map(r=>[r.id,r.source_fields.identity_read_at])),alternate_times:Object.fromEntries(rows.filter(r=>r.alternate_source_displays?.some(s=>s.source_read_at)).map(r=>[r.id,r.alternate_source_displays.map(s=>s.source_read_at||null)]))},rangeStatement:this.statement(range_ref,{...range,hash:await hash(range)},true,owner,at),statement:this.statement(key,{storage_version:7,evidence_set_hash,refs},true,owner,at)};
 }
 async observations(platform){return (await this.get('own:observations:'+platform))||[];}
 async evidenceBatch(rows,at,owner=null){
  const refs={},statements=[];
  for(const row of rows){const evidence={platform:row.platform,work_id:row.work_id,id:row.id,original_title:row.original_title,language:row.language,source_url:row.source_url,synopsis:typeof row.synopsis==='string'?row.synopsis:'',evidence_scope:row.evidence_scope||'official_synopsis',tags:row.tags||[]},fingerprint=await hash(evidence),id=row.id+':'+fingerprint.slice(0,24);refs[row.id]=id;statements.push(this.statement('own:evidence:'+id,{...evidence,evidence_id:id,evidence_hash:fingerprint,first_observed_at:at},true,owner,Date.parse(at)));}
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
  const snapshot={...catalog,rows,id:snapshot_id,fingerprint,first_captured_at:observed_at},observation={id:'seed:'+snapshot_id,platform:catalog.platform,snapshot_id,observed_at,at_ms:Date.parse(observed_at),candidate_count:rows.length,unchanged:false,coverage:catalog.coverage,...readingTimes(rows)};
  const pool=Object.fromEntries(rows.map(r=>[r.id,{...r,first_seen_at:observed_at,last_seen_at:observed_at}]));
  const evidence=await this.evidenceBatch(rows,observed_at);observation.evidence_refs=evidence.refs;
  const packed=await this.packedSnapshot(snapshot),packedObservation=await this.packedObservation(observation,evidence.refs,rows);
  await this.db.batch([
   ...evidence.statements,...packed.statements,packedObservation.statement,packedObservation.rangeStatement,
   this.statement('own:snapshot:'+snapshot_id,packed.value,true),this.statement('own:observations:'+catalog.platform,[observationIndex(observation)],true),this.statement('own:observation:'+catalog.platform+':'+observation.id,packedObservation.value,true),this.statement('own:catalog:'+catalog.platform,pool,true),
   this.statement('own:meta:'+catalog.platform,{platform:catalog.platform,last_success_at:observed_at,current_snapshot_id:snapshot_id,current_observation_id:observation.id,candidate_count:rows.length,known_work_count:rows.length,coverage:catalog.coverage,last_status:'success',last_error:null},true),
   ...entries.map(({row,entry})=>this.statement('own:link:'+row.id,entry,true)),...(last_attempt?[this.statement('own:attempt:'+catalog.platform,last_attempt,true)]:[]),this.statement('own:seed:'+catalog.platform,{ready:true,real_source_at:observed_at},true),...(catalog.platform==='reelshort'?[this.statement('own:seed:v4',{ready:true,real_source_at:observed_at},true)]:[])
  ]);
 }
 async capture(catalog,at=Date.now(),owner=null){
  if(!catalog.coverage?.read_complete||catalog.rows.length<20)throw new Error('采集范围不完整，保留旧版');
  const rows=catalog.rows.slice().sort((a,b)=>a.id.localeCompare(b.id));
  const fingerprint=await hash(rows.map(stableCounter)),snapshot_id=catalog.platform+':'+fingerprint.slice(0,24);
  const existing=await this.get('own:snapshot:'+snapshot_id),observations=await this.observations(catalog.platform),previous=observations[0],observed_at=new Date(at).toISOString();
  const snapshot={...catalog,rows,id:snapshot_id,fingerprint,first_captured_at:existing?.first_captured_at||observed_at};
  const observation={id:crypto.randomUUID(),platform:catalog.platform,snapshot_id,observed_at,at_ms:at,candidate_count:rows.length,unchanged:previous?.snapshot_id===snapshot_id,coverage:catalog.coverage,...readingTimes(rows)};
  const evidence=await this.evidenceBatch(rows,observed_at,owner);observation.evidence_refs=evidence.refs;
  // Content may be reused; observed_at always represents this real successful read.
  const retained=[observation,...observations].filter(o=>at-o.at_ms<=15*86400000).slice(0,80).map(observationIndex);
  if(!await this.get('own:archive:migrated:'+catalog.platform)){
   for(let offset=0;offset<observations.length;offset+=50)await this.db.batch(observations.slice(offset,offset+50).map(o=>this.statement('own:observation:'+catalog.platform+':'+o.id,o,true)));
   await this.set('own:archive:migrated:'+catalog.platform,{ready:true});
  }
  const pool=(await this.get('own:catalog:'+catalog.platform))||{},nextPool={...pool};
  for(const row of rows)nextPool[row.id]={...row,last_seen_at:observed_at,first_seen_at:pool[row.id]?.first_seen_at||observed_at};
  const packed=await this.packedSnapshot(snapshot,owner,at),packedObservation=await this.packedObservation(observation,evidence.refs,rows,owner,at);
  const results=await this.db.batch([...evidence.statements,...packed.statements,packedObservation.statement,packedObservation.rangeStatement,this.statement('own:snapshot:'+snapshot_id,packed.value,true,owner,at),this.statement('own:observation:'+catalog.platform+':'+observation.id,packedObservation.value,true,owner,at),this.statement('own:observations:'+catalog.platform,retained,false,owner,at),this.statement('own:catalog:'+catalog.platform,nextPool,false,owner,at),this.statement('own:meta:'+catalog.platform,{platform:catalog.platform,last_success_at:observed_at,current_snapshot_id:snapshot_id,current_observation_id:observation.id,candidate_count:rows.length,known_work_count:Object.keys(nextPool).length,coverage:catalog.coverage,last_status:'success',last_error:null},false,owner,at)]);
  if(owner&&results[evidence.statements.length+packed.statements.length+3].meta?.changes===0)throw new Error('任务写入权已失效，未写入新的观测');
  return {observation,snapshot,reused_content:!!existing};
 }
 async links(rows){return this.multi(rows.map(r=>'own:link:'+r.id));}
 async saveLinks(entries){if(entries.length)await this.db.batch(entries.map(({row,entry})=>this.statement('own:link:'+row.id,entry)));}
 async saveLinksOwned(job,entries,at=Date.now()){
  const statements=entries.map(({row,entry})=>this.statement('own:link:'+row.id,entry,false,job,at));
  const results=entries.length?await this.db.batch(statements):[];
  if(results.some(result=>result.meta?.changes===0))throw new Error('任务写入权已过期，未覆盖新缓存');
 }
 async fail(platform,message,at=Date.now(),owner=null){const current=await this.get('own:meta:'+platform)||{platform};await this.statement('own:meta:'+platform,{...current,last_status:'failed',last_error:String(message).slice(0,200),last_attempt_at:new Date(at).toISOString()},false,owner,at).run();}
 async board(platform,{sort='cumulative',search='',language='all',limit=20,observationId=null}={}){
  const meta=await this.get('own:meta:'+platform),observations=await this.observations(platform);
  const id=observationId||observations[0]?.id,current=id?(await this.get('own:observation:'+platform+':'+id)||observations.find(o=>o.id===id&&!o.index_only)):null;
  if(observationId&&!current)throw new Error('指定的观测记录不存在');
  if(!current)return {platform,meta:meta||null,rows:[],observed_at:null,coverage:null,history:[],candidate_count:0,eligible_count:0,sort,baseline_status:'等待首次采集'};
  const savedSnapshot=await this.get('own:snapshot:'+current.snapshot_id);
  if(!savedSnapshot)throw new Error('观测内容缺失');
  const snapshot={...savedSnapshot,coverage:current.coverage||savedSnapshot.coverage};
  const invalid=await this.get('own:invalid:'+snapshot.id);
  if(invalid)return {platform,meta,rows:[],observed_at:current.observed_at,observation_id:current.id,history:await this.history(platform),candidate_count:0,eligible_count:0,filtered_count:0,verified_link_count:0,sort,coverage:snapshot.coverage,metric:snapshot.metric,baseline_status:'这份测试榜已撤回：'+invalid.reason,invalid_reason:invalid.reason};
  const comparable=new Map(observations.filter(o=>!o.index_only).map(o=>[o.id,o])),wanted=[current.snapshot_id];comparable.set(current.id,current);
  const currentTimes=Object.values(current.row_times||{}).map(Date.parse),currentMin=currentTimes.length?Math.min(...currentTimes):current.at_ms,currentMax=currentTimes.length?Math.max(...currentTimes):current.at_ms;
  for(const hours of [1,24,168]){const tolerance=growthWindows[hours].tolerance,min=currentMin-hours*3600000-tolerance,max=currentMax-hours*3600000+tolerance;const archived=(await this.db.prepare("SELECT o.key,o.value FROM ranking_state o LEFT JOIN ranking_state r ON r.key='own:observation-range:'||substr(o.key,length('own:observation:')+1) WHERE o.key LIKE ? AND ((COALESCE(json_extract(r.value,'$.max_ms'),json_extract(o.value,'$.row_time_max_ms'),json_extract(o.value,'$.at_ms'))>=? AND COALESCE(json_extract(r.value,'$.min_ms'),json_extract(o.value,'$.row_time_min_ms'),json_extract(o.value,'$.at_ms')-300000)<=?) OR (json_extract(o.value,'$.range_ref') IS NOT NULL AND (r.key IS NULL OR json_extract(o.value,'$.range_ref')!=r.key)) OR (r.key IS NOT NULL AND (json_extract(o.value,'$.range_ref') IS NULL OR json_extract(r.value,'$.min_ms')!=json_extract(o.value,'$.row_time_min_ms') OR json_extract(r.value,'$.max_ms')!=json_extract(o.value,'$.row_time_max_ms'))))").bind('own:observation:'+platform+':%',min,max).all()).results;for(const r of archived){const o=await this.decode(r.key,JSON.parse(r.value));comparable.set(o.id,o);wanted.push(o.snapshot_id);}}
  const ids=[...new Set(wanted)],values=await this.multi(ids.map(id=>'own:snapshot:'+id)),invalidBaselines=await this.multi(ids.map(id=>'own:invalid:'+id)),snapshots=new Map([...values].filter(([,value])=>!invalidBaselines.has('own:invalid:'+value.id)).map(([key,value])=>[key.slice('own:snapshot:'.length),value]));
  for(const snapshot of snapshots.values())snapshot.rows_by_id=new Map(snapshot.rows.map(row=>[row.id,row]));
  const linkValues=await this.links(snapshot.rows);
  const evidenceValues=await this.multi([...new Set(Object.values(current.evidence_refs||{}))].map(id=>'own:evidence:'+id));
  const decorated=snapshot.rows.map(row=>{
   const evidence=evidenceValues.get('own:evidence:'+current.evidence_refs?.[row.id]),valid=evidence?.id===row.id&&evidence.platform===row.platform&&evidence.work_id===row.work_id&&evidence.original_title===row.original_title&&evidence.language===row.language;
   if(current.storage_version===7&&!valid)throw new Error('当前观测原文证据缺失或身份不符');
   const content=valid?{...row,synopsis:evidence.synopsis,tags:evidence.tags,source_url:evidence.source_url,evidence_scope:evidence.evidence_scope,evidence_id:evidence.evidence_id,evidence_observed_at:current.row_times?.[row.id]||current.observed_at}:{...row,evidence_id:null,evidence_observed_at:snapshot.first_captured_at,evidence_legacy:true};
   const link=linkValues.get('own:link:'+row.id),same=link?.original_title===row.original_title&&link?.language===row.language&&link?.work_id===row.work_id&&(link.status!=='verified'||row.counter.semantic_version!==platform+'.viewCount.work-detail-public-v1'||link.url===current.entry_metadata?.[row.id]?.actual_href),source_read_at=current.row_times?.[row.id]||current.observed_at,rowAt=Date.parse(source_read_at),source_fields=current.identity_times?.[row.id]?{...row.source_fields,identity_read_at:current.identity_times[row.id]}:row.source_fields,alternate_source_displays=row.alternate_source_displays?.map((display,i)=>({...display,...(current.alternate_times?.[row.id]?.[i]?{source_read_at:current.alternate_times[row.id][i]}:{})}));
   if(row.counter.semantic_version===platform+'.viewCount.work-detail-public-v1'&&(current.reading_schema!=='official-record-v1'||current.read_traces?.[row.id]?.source_url!==row.source_url))throw new Error('新计数字段缺少同出处读取证据');
   return {...content,...referenceTitle(row),source_fields,alternate_source_displays,source_read_at,source_read_trace:current.read_traces?.[row.id],...(current.entry_metadata?{episode_metadata:current.entry_metadata[row.id]??null}:{}),growth_1h:observedGrowth(row,[...comparable.values()],snapshots,rowAt,1),growth_24h:observedGrowth(row,[...comparable.values()],snapshots,rowAt,24),growth_168h:observedGrowth(row,[...comparable.values()],snapshots,rowAt,168),entry:same?link:null,total_display:row.counter.precision==='display_rounded'?row.counter.raw_display+'（约）':formatOwnedCount(row.counter.value),collection_display:formatOwnedCount(row.collection.value)};
  });
  const ranked=decorated.filter(row=>row.rank_eligible!==false);
  const filtered=ranked.filter(row=>(language==='all'||row.language===language)&&(!search||[row.title_zh,row.original_title,...row.tags].filter(Boolean).join(' ').toLowerCase().includes(search.toLowerCase())));
  const key=sort==='1h'?'growth_1h':sort==='24h'?'growth_24h':sort==='168h'?'growth_168h':null;
  const eligible=key?filtered.filter(row=>row[key].value!==null):filtered;
  const native=snapshot.metric?.ranking_mode==='native';
  eligible.sort((a,b)=>(key?b[key].value-a[key].value:native?a.native_rank-b.native_rank:b.counter.value-a.counter.value)||a.id.localeCompare(b.id));
  const rows=eligible.slice(0,Math.max(1,Math.min(200,limit))).map((row,i)=>({...row,analysis:analyzeWork(row),rank:i+1,display_tied:!key&&!native&&row.counter.precision==='display_rounded'&&eligible.some(other=>other.id!==row.id&&other.counter.value===row.counter.value),sort_value:key?row[key].value:native?row.native_rank:row.counter.value,sort_display:key?formatOwnedCount(row[key].value):native?'#'+row.native_rank:row.total_display}));
  const baseline_reasons=key?Object.fromEntries([...new Set(filtered.filter(r=>r[key].value===null).map(r=>r[key].reason))].map(reason=>[reason,filtered.filter(r=>r[key].value===null&&r[key].reason===reason).length])):{};
  const allEligible=key?ranked.filter(row=>row[key].value!==null):ranked;
  const ranking_completeness={has_twenty_rows:rows.length>=20,source_has_twenty_eligible:allEligible.length>=20,declared_scope_complete:snapshot.coverage?.declared_scope_complete??!!snapshot.coverage?.read_complete,window_all_eligible:allEligible.length===ranked.length&&ranked.length>0,declared_scope_count:snapshot.coverage?.declared_scope_count||ranked.length,measured_count:ranked.length,window_eligible_count:allEligible.length,window_pending_count:ranked.length-allEligible.length,field_span_seconds:(currentMax-currentMin)/1000,public_directory_complete:!!snapshot.coverage?.public_directory_complete,platform_catalogue_complete:!!snapshot.coverage?.platform_catalogue_complete};
  ranking_completeness.complete_captured_scope_top20=ranking_completeness.source_has_twenty_eligible&&ranking_completeness.declared_scope_complete&&ranking_completeness.window_all_eligible&&ranking_completeness.field_span_seconds<=20*60;
  ranking_completeness.complete_platform_top20=ranking_completeness.complete_captured_scope_top20&&ranking_completeness.platform_catalogue_complete;
  return {platform,meta,observed_at:current.observed_at,observation_id:current.id,snapshot_id:current.snapshot_id,rows,sort,candidate_count:ranked.length,discovery_candidate_count:snapshot.rows.length,filtered_count:filtered.length,eligible_count:eligible.length,verified_link_count:rows.filter(r=>r.entry?.status==='verified').length,coverage:snapshot.coverage,metric:snapshot.metric,languages:[...new Set(snapshot.rows.map(r=>r.language))],history:await this.history(platform),baseline_status:key&&filtered.length>0&&eligible.length===0?(snapshot.metric?.growth_supported===false?'这次观测没有可比整数，暂不提供变化榜':growthWindows[Number(sort.slice(0,-1))].label+'基线正在积累'):null,baseline_reasons,ranking_completeness,comparison:key?{hours:Number(sort.slice(0,-1)),tolerance_minutes:growthWindows[Number(sort.slice(0,-1))].tolerance/60000,comparable:eligible.length,candidates:filtered.length,top_count:rows.length,top_target:20,complete_top20:rows.length>=20&&ranking_completeness.complete_captured_scope_top20}:null,content_fingerprint:snapshot.fingerprint,source_updated_at:null};
 }
 async recent(platform,at=Date.now()){
  const archived=(await this.db.prepare("SELECT json_object('id',json_extract(value,'$.id'),'platform',json_extract(value,'$.platform'),'snapshot_id',json_extract(value,'$.snapshot_id'),'observed_at',json_extract(value,'$.observed_at'),'at_ms',json_extract(value,'$.at_ms'),'candidate_count',json_extract(value,'$.candidate_count'),'unchanged',json_extract(value,'$.unchanged')) AS value FROM ranking_state WHERE key LIKE ? AND json_extract(value,'$.at_ms') BETWEEN ? AND ?").bind('own:observation:'+platform+':%',at-3600000,at).all()).results.map(r=>JSON.parse(r.value));
  const recent=(await this.observations(platform)).filter(o=>o.at_ms>=at-3600000&&o.at_ms<=at),within=[...new Map([...archived,...recent].map(o=>[o.id,o])).values()].sort((a,b)=>b.at_ms-a.at_ms),invalid=await this.multi([...new Set(within.map(o=>'own:invalid:'+o.snapshot_id))]),observations=within.filter(o=>!invalid.has('own:invalid:'+o.snapshot_id));
  return {observations:observations.slice(0,40).map(observationView),successful_reads:observations.length,window_start:new Date(at-3600000).toISOString(),window_end:new Date(at).toISOString()};
 }
 async history(platform,before=Number.MAX_SAFE_INTEGER,limit=80){const archived=(await this.db.prepare("SELECT json_object('id',json_extract(value,'$.id'),'platform',json_extract(value,'$.platform'),'snapshot_id',json_extract(value,'$.snapshot_id'),'observed_at',json_extract(value,'$.observed_at'),'at_ms',json_extract(value,'$.at_ms'),'candidate_count',json_extract(value,'$.candidate_count'),'unchanged',json_extract(value,'$.unchanged')) AS value FROM ranking_state WHERE key LIKE ? AND json_extract(value,'$.at_ms')<? ORDER BY json_extract(value,'$.at_ms') DESC LIMIT ?").bind('own:observation:'+platform+':%',before,limit).all()).results.map(r=>JSON.parse(r.value));const recent=(await this.observations(platform)).filter(o=>o.at_ms<before),rows=[...new Map([...archived,...recent].map(o=>[o.id,o])).values()].sort((a,b)=>b.at_ms-a.at_ms).slice(0,limit),invalid=await this.multi([...new Set(rows.map(r=>'own:invalid:'+r.snapshot_id))]);return rows.map(r=>observationView({...r,...(invalid.has('own:invalid:'+r.snapshot_id)?{invalid_reason:invalid.get('own:invalid:'+r.snapshot_id).reason}:{})}));}
 async acquire(platform,at=Date.now(),duration=120000,{scheduled=false}={}){
  const token=crypto.randomUUID(),key='own:lease:'+platform;
  const result=await this.db.prepare("INSERT INTO ranking_state(key,value) SELECT ?,? WHERE "+(scheduled?"EXISTS (SELECT 1 FROM ranking_state WHERE key='own:official:schedule' AND json_extract(value,'$.enabled')=1)":'1')+" ON CONFLICT(key) DO UPDATE SET value=excluded.value WHERE json_extract(ranking_state.value,'$.until')<=?").bind(key,JSON.stringify({token,until:at+duration}),at).run();
  return result.meta?.changes===0?null:token;
 }
 async startJob(job,at=Date.now()){
  const condition="EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.token')=? AND json_extract(value,'$.until')>?)"+(job.mode==='scheduled'?" AND EXISTS (SELECT 1 FROM ranking_state WHERE key='own:official:schedule' AND json_extract(value,'$.enabled')=1)":''),results=await this.db.batch([
   this.db.prepare('INSERT INTO ranking_state(key,value) SELECT ?,? WHERE '+condition).bind('own:job:'+job.id,JSON.stringify(job),'own:lease:'+job.platform,job.token,at),
   this.db.prepare('INSERT INTO ranking_state(key,value) SELECT ?,? WHERE EXISTS (SELECT 1 FROM ranking_state WHERE key=?) ON CONFLICT(key) DO UPDATE SET value=excluded.value').bind('own:active:'+job.platform,JSON.stringify(job.id),'own:job:'+job.id)
  ]);if(results[0].meta?.changes>0)return true;await this.release(job.platform,job.token,at);return false;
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

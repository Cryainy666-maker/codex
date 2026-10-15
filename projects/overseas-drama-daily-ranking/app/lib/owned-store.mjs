import {scheduleWriteGuard} from './schedule-policy.mjs';
import {identity,formatOwnedCount} from './source-adapters.mjs';
import {referenceTitle} from './owned-titles.mjs';
import {analyzeWork} from './owned-analysis.mjs';
import {decodeBounded,inspectBoundedHeader,chunkPrefixFor} from './bounded-json.mjs';
import {guardedStatement,readPhysicalMany,writeLogicalRecords,pruneMutableChunks} from './bounded-kv.mjs';
import {projectionIntegrityAvailable,chunkOwnerKey,protectedLogicalKey} from './projection-integrity.mjs';
import {entryMatchesRow,GOODSHORT_API_SEMANTIC} from './source-entry-policy.mjs';
import {classifyCohort,CLASSIFICATION_POLICY} from './content-classification.mjs';
import {CLASSIFICATION_REGISTRY} from './content-classification-registry.mjs';
import {validateGoodshortApiDiscovery,validateGoodshortApiDiscoveryCore} from './goodshort-api-schema.mjs';
import {validateGoodshortComparisonReferences} from './goodshort-quality-reference.mjs';
import {SCENE_KIND,SCENE_READING,SCENE_SEMANTIC,deriveSceneArchiveCore,withSceneHashes,sceneClockFields,validateSceneClocks,validateSceneArchive,sceneReferenceIdentity,validateSceneReferencePair} from './sceneweaver-schema.mjs';
export const PROJECTION_RULES='owned-board-v12-calendar-20261015-2:'+CLASSIFICATION_POLICY.version+':'+CLASSIFICATION_REGISTRY.version;
export const stableCounter=row=>{const {identity_read_at,...sourceFields}=row.source_fields||{};return [row.id,row.original_title,row.language,row.episodes,row.tags,row.book_type,row.content_kind,row.counter,row.collection,row.native_positions,row.native_rank,row.rank_eligible,sourceFields,row.alternate_source_displays?.map(({source_read_at,...evidence})=>evidence)];};
const hash=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(value))))).map(v=>v.toString(16).padStart(2,'0')).join('');
export const savedContentCore=body=>{if(body.encoding!==undefined&&body.encoding!=='count-fields-v1')throw new Error('未知作品内容编码');return body.encoding==='count-fields-v1'?{encoding:body.encoding,row:body.row,counter_keys:body.counter_keys,collection_keys:body.collection_keys}:body.row;};
export function restoreCountFields(template,keys,value,display){if(!Array.isArray(keys)||new Set(keys).size!==keys.length||!keys.includes('value')||keys.some(k=>typeof k!=='string'))throw new Error('计数字段顺序定义无效');return Object.fromEntries(keys.map(key=>[key,key==='value'?value:key==='raw_display'?display:template[key]]));}
export function restoreIndexedRow(body,state){if(Object.keys(state).some(k=>!['counter_value','counter_display','collection_value','collection_display','source_fields','alternate_source_displays'].includes(k)))throw new Error('计数状态含未知字段');return {...structuredClone(body.row),counter:restoreCountFields(body.row.counter,body.counter_keys,state.counter_value,state.counter_display),collection:restoreCountFields(body.row.collection,body.collection_keys,state.collection_value,state.collection_display),source_fields:structuredClone(state.source_fields),alternate_source_displays:structuredClone(state.alternate_source_displays)};}
export const growthWindows={1:{tolerance:10*60000,label:'一小时'},24:{tolerance:30*60000,label:'24小时'},168:{tolerance:60*60000,label:'七天'}};
export function validateObservationClocks(observation,refs){
 if(observation.reading_schema===SCENE_READING)return validateSceneClocks(observation,refs);
 if(observation.min_reader!==undefined&&observation.min_reader>10)throw new Error('未知观测读取契约');
 const times=observation.row_times,ids=Object.keys(refs);
 if(!Number.isSafeInteger(observation.at_ms)||Date.parse(observation.observed_at)!==observation.at_ms||!times||Array.isArray(times)||typeof times!=='object'||Object.keys(times).length!==ids.length||ids.some(id=>typeof times[id]!=='string'||!Number.isFinite(Date.parse(times[id]))))throw new Error('观测字段读取时间缺失或无效');
 const clockValues=ids.map(id=>Date.parse(times[id]));if(observation.row_time_min_ms!==undefined&&observation.row_time_min_ms!==Math.min(...clockValues)||observation.row_time_max_ms!==undefined&&observation.row_time_max_ms!==Math.max(...clockValues))throw new Error('观测字段读取时间边界不一致');
 if(observation.reading_schema!==undefined&&observation.reading_schema!=='official-record-v1')throw new Error('未知字段读取证据格式');
 if(observation.reading_schema==='official-record-v1'){
  const traces=observation.read_traces;if(!traces||Object.keys(traces).length!==ids.length)throw new Error('逐作品读取证据缺失');
  for(const id of ids){const t=traces[id],a=Date.parse(t?.request_started_at),b=Date.parse(t?.response_headers_received_at),c=Date.parse(t?.response_completed_at);if(!t||!Number.isFinite(a)||!Number.isFinite(b)||!Number.isFinite(c)||a>b||b>c||c>observation.at_ms||t.response_completed_at!==times[id]||!/^https:\/\//.test(t.source_url)||!/^[a-f0-9]{64}$/.test(t.response_sha256)||!Number.isSafeInteger(t.bytes)||t.bytes<0||t.statistics_updated_at!==null)throw new Error('逐作品读取时钟、出处或哈希证据无效');}
 }
}
export function validateDiscoveryClosure(observation,archive,ids,archiveHash,scopeHash,rows=null,options={}){
 const coverage=observation.coverage,discovery=archive?.discovery;
 if(archive?.version===10||coverage?.channel!==undefined||archive?.channel!==undefined)return validateGoodshortApiDiscoveryCore(observation,archive,ids,archiveHash,scopeHash,rows,options);
 if(coverage?.kind!=='durable_public_directory')return;
 if(!archive||archive.version!==8||archive.platform!==observation.platform||archive.id!==coverage.discovery_pass_id||archive.hash!==archiveHash||!discovery||discovery.complete!==true||!Array.isArray(discovery.seen_ids)||new Set(discovery.seen_ids).size!==discovery.seen_ids.length||coverage.declared_scope_count!==ids.length||coverage.scope_version!==scopeHash||JSON.stringify(discovery.seen_ids.slice().sort())!==JSON.stringify(ids))throw new Error('观测发现范围归档身份、哈希或作品集合不一致');
 const pages=Object.values(discovery.pages||{}),pageNumbers=new Set(pages.map(page=>page.page));
 if(!pages.length||pages.some(page=>!Array.isArray(page.ids)||!Number.isSafeInteger(page.page)||page.page<1)||JSON.stringify([...new Set(pages.flatMap(page=>page.ids))].sort())!==JSON.stringify(ids)||coverage.pages_read!==pageNumbers.size||coverage.total_pages!==discovery.reported_pages||coverage.total_declared!==discovery.reported_total)throw new Error('观测发现范围页证据或计数不一致');
 const directoryComplete=pageNumbers.size===discovery.reported_pages&&[...pageNumbers].every(page=>page<=discovery.reported_pages),totalCovered=discovery.reported_total===null||ids.length>=discovery.reported_total;
 if(coverage.public_directory_complete!==(directoryComplete&&totalCovered&&!discovery.source_movement))throw new Error('观测发现范围完整性与原始页证据不一致');
}
function readingTimes(rows){const row_times=Object.fromEntries(rows.filter(r=>r.source_read_at).map(r=>[r.id,r.source_read_at])),values=Object.values(row_times).map(Date.parse);return {row_times,row_time_min_ms:values.length?Math.min(...values):null,row_time_max_ms:values.length?Math.max(...values):null,...(rows.some(r=>r.source_read_trace)?{reading_schema:'official-record-v1',read_traces:Object.fromEntries(rows.map(r=>[r.id,r.source_read_trace]))}:{}),...(rows.some(r=>r.episode_metadata!==undefined)?{entry_metadata:Object.fromEntries(rows.map(r=>[r.id,r.episode_metadata??null]))}:{})};}
export function observationView(o){return {id:o.id,platform:o.platform,snapshot_id:o.snapshot_id,observed_at:o.observed_at,at_ms:o.at_ms,candidate_count:o.candidate_count,unchanged:!!o.unchanged,...(o.invalid_reason?{invalid_reason:o.invalid_reason}:{})};}
const observationIndex=o=>({...observationView(o),index_only:true});
const countRows=rows=>rows.map(row=>({id:row.id,rank_eligible:row.rank_eligible!==false,counter:row.counter}));
export function observedGrowth(row,observations,snapshots,at,hours){
 if(row.counter.comparison_eligible===false)return {value:null,reason:'同一公开计数通道回退，等待核对后再参与增长比较',baseline_at:null};
 if(row.counter.growth_supported===false||row.counter.precision!=='public_integer'||!Number.isSafeInteger(row.counter.value)||row.counter.value<0)return {value:null,reason:row.counter.precision==='display_rounded'?'官网仅公开约值，不计算小时或日增长':'官网未公开可比整数计数',baseline_at:null};
 const target=at-hours*3600000,tolerance=growthWindows[hours]?.tolerance;
 if(!Number.isFinite(at)||!Number.isFinite(tolerance))return {value:null,reason:'字段读取时间或比较窗口无效',baseline_at:null};
 const timeOf=o=>o.row_times?.[identity(row)]?Date.parse(o.row_times[identity(row)]):o.storage_version===7?NaN:o.at_ms;
 const candidates=observations.filter(o=>timeOf(o)<=at&&Math.abs(timeOf(o)-target)<=tolerance).sort((a,b)=>Math.abs(timeOf(a)-target)-Math.abs(timeOf(b)-target)||timeOf(b)-timeOf(a));
 for(const observation of candidates){
  const snapshot=snapshots.get(observation.snapshot_id),baseline=snapshot?.rows_by_id?snapshot.rows_by_id.get(identity(row)):snapshot?.rows.find(r=>r.id===identity(row));
  if(!baseline||baseline.rank_eligible===false)continue;
  if(baseline.counter.comparison_eligible===false||baseline.counter.growth_supported===false||!Number.isSafeInteger(baseline.counter.value)||baseline.counter.value<0)continue;
  if(baseline.counter.field!==row.counter.field||baseline.counter.semantic_version!==row.counter.semantic_version||baseline.counter.precision!==row.counter.precision)continue;
  if(row.counter.semantic_version===SCENE_SEMANTIC&&(!row.counter.comparison_scope_hash||baseline.counter.comparison_scope_hash!==row.counter.comparison_scope_hash))continue;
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
export function renderBoardModel({platform,meta,current,snapshot,decorated,currentMin,currentMax},{sort='cumulative',search='',language='all',content='all',limit=20,history=[],classificationRegistry=CLASSIFICATION_REGISTRY}={}){
 const cohort=classifyCohort(decorated.filter(row=>row.rank_eligible!==false),content,classificationRegistry),ranked=cohort.rows,contentRows=cohort.selected;
 const filtered=contentRows.filter(row=>(language==='all'||row.language===language)&&(!search||[row.title_zh,row.original_title,...row.tags].filter(Boolean).join(' ').toLowerCase().includes(search.toLowerCase())));
 const calendar=sort==='day'||sort==='week',key=calendar?'period_growth':sort==='1h'?'growth_1h':sort==='24h'?'growth_24h':sort==='168h'?'growth_168h':null,eligible=key?filtered.filter(row=>row[key].value!==null):filtered,native=snapshot.metric?.ranking_mode==='native';
 eligible.sort((a,b)=>(key?b[key].value-a[key].value:native?a.native_rank-b.native_rank:b.counter.value-a.counter.value)||a.id.localeCompare(b.id));
 const rows=eligible.slice(0,Math.max(1,Math.min(200,limit))).map((row,i)=>({...row,analysis:analyzeWork(row),rank:i+1,display_tied:!key&&!native&&row.counter.precision==='display_rounded'&&eligible.some(other=>other.id!==row.id&&other.counter.value===row.counter.value),sort_value:key?row[key].value:native?row.native_rank:row.counter.value,sort_display:key?formatOwnedCount(row[key].value):native?'#'+row.native_rank:row.total_display}));
 const baseline_reasons=key?Object.fromEntries([...new Set(filtered.filter(r=>r[key].value===null).map(r=>r[key].reason))].map(reason=>[reason,filtered.filter(r=>r[key].value===null&&r[key].reason===reason).length])):{};
 const allEligible=key?ranked.filter(row=>row[key].value!==null):ranked;
 const ranking_completeness={has_twenty_rows:rows.length>=20,source_has_twenty_eligible:allEligible.length>=20,declared_scope_complete:snapshot.coverage?.declared_scope_complete??!!snapshot.coverage?.read_complete,window_all_eligible:allEligible.length===ranked.length&&ranked.length>0,declared_scope_count:snapshot.coverage?.declared_scope_count||ranked.length,measured_count:ranked.length,window_eligible_count:allEligible.length,window_pending_count:ranked.length-allEligible.length,field_span_seconds:(currentMax-currentMin)/1000,public_directory_complete:!!snapshot.coverage?.public_directory_complete,platform_catalogue_complete:!!snapshot.coverage?.platform_catalogue_complete};
 ranking_completeness.complete_captured_scope_top20=ranking_completeness.source_has_twenty_eligible&&ranking_completeness.declared_scope_complete&&ranking_completeness.window_all_eligible&&ranking_completeness.field_span_seconds<=20*60;
 ranking_completeness.complete_platform_top20=ranking_completeness.complete_captured_scope_top20&&ranking_completeness.platform_catalogue_complete;
 const classification_scope={content_filter:content,policy_version:cohort.policy_version,registry_version:cohort.registry_version,basis:'current_verified_registry',historical_classification:false,counts:cohort.counts,selected_count:contentRows.length,window_eligible_count:eligible.length,classification_complete:cohort.counts.pending===0};
 const scopeEligible=key?contentRows.filter(row=>row[key].value!==null):contentRows;
 const completeSelected=content==='all'?ranking_completeness.complete_captured_scope_top20:content!=='pending'&&classification_scope.classification_complete&&ranking_completeness.declared_scope_complete&&contentRows.length>=20&&scopeEligible.length===contentRows.length&&ranking_completeness.field_span_seconds<=20*60;
 ranking_completeness.source_complete_captured_scope_top20=ranking_completeness.complete_captured_scope_top20;
 ranking_completeness.source_complete_platform_top20=ranking_completeness.complete_platform_top20;
 if(content!=='all'){ranking_completeness.complete_captured_scope_top20=completeSelected;ranking_completeness.complete_platform_top20=completeSelected&&ranking_completeness.platform_catalogue_complete;}
 const emptyReason=content!=='all'&&ranked.length>0&&contentRows.length===0?({ai_portrait:'尚未核实到符合条件的竖屏 AI 真人短剧',ai_animation:'尚未核实到 AI 漫剧',conventional:'尚未核实到普通真人短剧',pending:'当前候选没有待核验作品'}[content]||'当前类型暂无合格作品'):null;
 return {platform,meta,reading_bounds:{start_at:current.id&&Number.isFinite(currentMin)?new Date(currentMin).toISOString():null,end_at:current.id&&Number.isFinite(currentMax)?new Date(currentMax).toISOString():null},observed_at:current.observed_at,observation_id:current.id,snapshot_id:current.snapshot_id,rows,sort,content_filter:content,classification_scope,classification_empty_reason:emptyReason,candidate_count:ranked.length,discovery_candidate_count:snapshot.rows.length,filtered_count:filtered.length,eligible_count:eligible.length,verified_link_count:rows.filter(r=>r.entry?.status==='verified').length,coverage:snapshot.coverage,metric:snapshot.metric,languages:[...new Set(snapshot.rows.map(r=>r.language))],history,baseline_status:key&&filtered.length>0&&eligible.length===0?(snapshot.metric?.growth_supported===false?'这次观测没有可比整数，暂不提供变化榜':(calendar?'日历边界采样':growthWindows[Number(sort.slice(0,-1))].label)+'基线正在积累'):null,baseline_reasons,ranking_completeness,comparison:key?{hours:calendar?null:Number(sort.slice(0,-1)),tolerance_minutes:calendar?10:growthWindows[Number(sort.slice(0,-1))].tolerance/60000,comparable:eligible.length,candidates:filtered.length,top_count:rows.length,top_target:20,complete_top20:rows.length>=20&&completeSelected}:null,content_fingerprint:snapshot.fingerprint,source_updated_at:null};
}
export class OwnedStore{
 constructor(binding){if(!binding)throw new Error('独立榜单数据库尚未就绪');this.db=binding;}
 statement(key,value,ignore=false,owner=null,at=Date.now()){
  return guardedStatement(this.db,key,value,ignore,owner,at);
 }
 async logicalRaw(key,value){
  let reading;
  if(this.projectionReads&&value?.storage_version===9&&value.storage_encoding==='bounded-json-v1'){
   reading=this.projectionReads.get(key);if(!reading||reading.root.hash!==value.hash){reading={root:value,keys:new Set()};this.projectionReads.set(key,reading);}
  }
  return decodeBounded(key,value,async refs=>{if(reading)for(const ref of refs)reading.keys.add(ref);return readPhysicalMany(this.db,refs);});
 }
 async raw(key){const row=await this.db.prepare('SELECT value FROM ranking_state WHERE key=?').bind(key).first();return row?this.logicalRaw(key,JSON.parse(row.value)):null;}
 async get(key){return this.decode(key,await this.raw(key));}
 async set(key,value){const mutable=/^own:(?:catalog:[a-z]+|catalog-pass:[a-z]+)$/.test(key),written=await writeLogicalRecords(this.db,[{key,value}],{finalKeys:[key],trackKeys:mutable?[key]:[]});if(mutable)await pruneMutableChunks(this.db,key,written.roots.get(key));return written;}
 async updateJob(job,at=Date.now()){
  if(job.platform!=='sceneweaver'||!job.catalog_checkpoint)return this.statement('own:job:'+job.id,job,false,job,at).run();
  const checkpoint=job.catalog_checkpoint,key='own:catalog-pass:sceneweaver:checkpoint:'+job.id,digest=await hash(checkpoint),next={...job,catalog_checkpoint_ref:{version:11,key,hash:digest}};delete next.catalog_checkpoint;
  const written=await writeLogicalRecords(this.db,[{key,value:{version:11,platform:'sceneweaver',job_id:job.id,hash:digest,checkpoint}},{key:'own:job:'+job.id,value:next}],{owner:job,at,finalKeys:[key,'own:job:'+job.id],trackKeys:[key]});
  Object.assign(job,next);delete job.catalog_checkpoint;
  await pruneMutableChunks(this.db,key,written.roots.get(key),{owner:job,at});return written;
 }
 async loadCatalogCheckpoint(job){
  const ref=job.catalog_checkpoint_ref;if(!ref)return job.catalog_checkpoint;
  if(job.platform!=='sceneweaver'||ref.version!==11||ref.key!=='own:catalog-pass:sceneweaver:checkpoint:'+job.id)throw new Error('目录断点引用身份无效');
  const saved=await this.raw(ref.key);
  if(saved?.version!==11||saved.platform!=='sceneweaver'||saved.job_id!==job.id||saved.hash!==ref.hash||await hash(saved.checkpoint)!==ref.hash)throw new Error('目录断点引用缺失或hash不符');
  return saved.checkpoint;
 }
 async saveCatalogPass(job,pass,records,expectedGeneration,at=Date.now()){
  if(pass.platform!==job.platform||![8,10].includes(pass.version)||pass.version===10&&(pass.platform!=='goodshort'||pass.channel!=='goodshort-genres-search-v1'||pass.measurement?.stage_encoding!=='api-pages-v10')||typeof pass.generation!=='string')throw new Error('持久目录来源或代际无效');
  const previous=await this.raw('own:catalog-pass:'+job.platform),discard=previous?.measurement&&previous.measurement.id!==pass.measurement?.id&&!previous.measurement.archive_observation_id?previous.measurement.id:null;
  const baseOwner={...job};delete baseOwner.pass_generation;const owner=expectedGeneration?{...baseOwner,pass_generation:expectedGeneration}:baseOwner;
  for(const record of records)if(!record.key.startsWith('own:catalog-pass-row:'+job.platform+':')&&!record.key.startsWith('own:catalog-pass-batch:'+job.platform+':')&&!record.key.startsWith('own:discovery-pass:'+job.platform+':'))throw new Error('持久采集行写入越界');
  const passKey='own:catalog-pass:'+job.platform;
  const tracked=[passKey,...records.filter(record=>record.key.startsWith('own:catalog-pass-batch:')).map(record=>record.key)],written=await writeLogicalRecords(this.db,[...records,{key:passKey,value:pass}],{owner,at,finalKeys:[passKey],trackKeys:tracked});
  job.pass_generation=pass.generation;await this.updateJob(job,at);
  for(const [key,current]of written.roots)await pruneMutableChunks(this.db,key,current,{owner:job,at});
  if(discard)await this.discardStaging(job,discard,at);
 }
 async discardStaging(job,measurementId,at=Date.now()){
  const condition=" AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.generation')=? AND (json_extract(value,'$.measurement.id') IS NULL OR json_extract(value,'$.measurement.id')!=? OR json_extract(value,'$.measurement.archive_observation_id') IS NOT NULL)) AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.token')=? AND json_extract(value,'$.until')>?) AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND value=?)"+scheduleWriteGuard(job),args=['own:catalog-pass:'+job.platform,job.pass_generation,measurementId,'own:lease:'+job.platform,job.token,at,'own:active:'+job.platform,JSON.stringify(job.id)];
  for(const type of ['row','batch']){
   const prefix='own:catalog-pass-'+type+':'+job.platform+':'+measurementId+':';let after='';
   while(true){
    const rows=(await this.db.prepare('SELECT key FROM ranking_state WHERE key>=? AND key<? AND key>? ORDER BY key LIMIT 64').bind(prefix,prefix+'\uffff',after).all()).results||[];
    if(!rows.length)break;
    for(let offset=0;offset<rows.length;offset+=4){const statements=[];for(const {key}of rows.slice(offset,offset+4)){const chunkPrefix=await chunkPrefixFor(key);statements.push(this.db.prepare('DELETE FROM ranking_state WHERE key>=? AND key<?'+condition).bind(chunkPrefix,chunkPrefix+'\uffff',...args),this.db.prepare('DELETE FROM ranking_state WHERE key=?'+condition).bind(key,...args),this.db.prepare('DELETE FROM ranking_state WHERE key=?'+condition).bind(chunkOwnerKey(chunkPrefix),...args));}await this.db.batch(statements);}
    after=rows.at(-1).key;
   }
  }
 }
 async claimedWriter(job,at=Date.now()){
  const row=await this.db.prepare("SELECT 1 AS allowed WHERE EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.token')=? AND json_extract(value,'$.until')>?) AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND value=?)"+scheduleWriteGuard(job)+(job.pass_generation?" AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.generation')=?)":'')).bind('own:lease:'+job.platform,job.token,at,'own:active:'+job.platform,JSON.stringify(job.id),...(job.pass_generation?['own:catalog-pass:'+job.platform,job.pass_generation]:[])).first();
  return row?.allowed===1;
 }
 async archiveCatalogPass(job,observation,at=Date.now()){
  const pass=await this.raw('own:catalog-pass:'+job.platform);if(pass?.generation!==job.pass_generation||!pass.measurement?.completed_at)throw new Error('持久采集封存代际失效');
  pass.measurement.archive_observation_id=observation.id;pass.measurement.archive_snapshot_id=observation.snapshot_id;
  const passKey='own:catalog-pass:'+job.platform;
  const written=await writeLogicalRecords(this.db,[{key:passKey,value:pass}],{owner:job,at,finalKeys:[passKey],trackKeys:[passKey]});
  await pruneMutableChunks(this.db,passKey,written.roots.get(passKey),{owner:job,at});
  await this.discardStaging(job,pass.measurement.id,at);
 }
 async multi(keys){const found=await readPhysicalMany(this.db,keys);for(const [key,value]of found)found.set(key,await this.decode(key,value));return found;}
 async decode(key,value){
  value=await this.logicalRaw(key,value);
  if(value&&key.startsWith('own:evidence:')){
   const {platform,work_id,id,original_title,language,source_url,synopsis,evidence_scope,tags}=value,raw={platform,work_id,id,original_title,language,source_url,synopsis,evidence_scope,tags},fingerprint=await hash(raw),ref=key.slice('own:evidence:'.length);
   if(value.evidence_hash!==fingerprint||value.evidence_id!==ref||ref!==id+':'+fingerprint.slice(0,24)||identity(value)!==id)throw new Error('原文证据身份或内容哈希不一致');return value;
  }
  if(!value)return value;if(value.storage_version!==undefined&&value.storage_version!==7)throw new Error('不支持的存储版本');if(value.storage_version!==7)return value;
  if(key.startsWith('own:snapshot:')){
   if(!Array.isArray(value.row_states)||value.row_count!==value.row_states.length)throw new Error('计数快照引用数量不一致');
   let refs;if(value.storage_encoding==='content-index-v1'){const index=await this.raw(value.content_index_ref);if(!index||index.platform!==value.platform||index.index_hash!==await hash(index.refs)||value.content_index_ref!=='own:content-index:'+value.platform+':'+index.index_hash||index.refs.length!==value.row_count)throw new Error('作品索引引用数量或哈希不一致');refs=index.refs;}else if(value.storage_encoding===undefined)refs=value.row_states.map(s=>s.content_ref);else throw new Error('未知快照存储编码');
   const bodies=await this.multi([...new Set(refs)]),rows=[];
   for(let i=0;i<value.row_states.length;i++){const state=value.row_states[i],ref=refs[i],body=bodies.get(ref);if(!body||body.row.platform!==value.platform||body.content_hash!==await hash(savedContentCore(body))||ref!=='own:content:'+value.platform+':'+body.content_hash)throw new Error('作品静态引用缺失或身份校验失败');if(value.storage_encoding==='content-index-v1'){if(body.encoding!=='count-fields-v1')throw new Error('作品字段编码不一致');rows.push(restoreIndexedRow(body,state));}else{if(body.row.id!==state.id)throw new Error('作品静态引用身份不一致');const {content_ref,id,...dynamic}=state;rows.push({...structuredClone(body.row),...structuredClone(dynamic),id});}}
   if(new Set(rows.map(r=>r.id)).size!==rows.length||value.row_identity_hash!==await hash(rows.map(r=>r.id))||rows.some(r=>identity(r)!==r.id)||value.fingerprint!==await hash(rows.map(stableCounter)))throw new Error('计数快照身份或计数内容不一致');
   if(value.count_index_ref){const index=await this.checkedIndex(value.count_index_ref,'count-index-v1');if(index.snapshot_id!==value.id||index.platform!==value.platform||index.fingerprint!==value.fingerprint||index.row_identity_hash!==value.row_identity_hash||await hash(index.rows)!==await hash(countRows(rows)))throw new Error('计数索引与正式快照内容不一致');}
   const {row_states,...snapshot}=value;return {...snapshot,rows};
  }
  if(key.startsWith('own:observation:')){
   if(value.min_reader===11&&(value.platform!=='sceneweaver'||value.coverage?.kind!==SCENE_KIND||value.reading_schema!==SCENE_READING)||value.min_reader>11)throw new Error('未知正式观测契约');
   if((value.min_reader===10||value.coverage?.channel!==undefined)&&value.coverage?.kind!=='durable_public_directory')throw new Error('公开列表归档缺少受保护的发现闭包');
   const set=await this.raw(value.evidence_set_ref);if(!set||set.evidence_set_hash!==await hash(set.refs)||value.evidence_set_ref!=='own:evidence-set:'+value.platform+':'+set.evidence_set_hash)throw new Error('观测原文引用缺失或校验失败');
   for(const [id,ref]of Object.entries(set.refs))if(!id.startsWith(value.platform+':')||!ref.startsWith(id+':'))throw new Error('原文引用作品身份不一致');
   validateObservationClocks(value,set.refs);
   if(value.platform==='sceneweaver'||value.coverage?.kind===SCENE_KIND){
    const archive=await this.raw('own:discovery-pass:sceneweaver:'+value.coverage?.discovery_pass_id),snapshot=await this.get('own:snapshot:'+value.snapshot_id);
    if(!snapshot)throw new Error('AI系列观测快照缺失');
    const evidence=await this.multi([...new Set(Object.values(set.refs))].map(ref=>'own:evidence:'+ref));
    const rows=snapshot.rows.map(row=>{const e=evidence.get('own:evidence:'+set.refs[row.id]);if(!e||e.id!==row.id||e.platform!==row.platform||e.work_id!==row.work_id||e.original_title!==row.original_title||e.language!==row.language)throw new Error('AI系列原文与作品身份不一致');return {...row,synopsis:e.synopsis,tags:e.tags,source_url:e.source_url,evidence_scope:e.evidence_scope};});
    await validateSceneArchive(value,archive,rows);
   }
   if(value.clock_index_ref){const index=await this.checkedIndex(value.clock_index_ref,'clock-index-v1');if(index.platform!==value.platform||index.observation_id!==value.id||index.snapshot_id!==value.snapshot_id||index.at_ms!==value.at_ms||index.observed_at!==value.observed_at||index.row_time_min_ms!==value.row_time_min_ms||index.row_time_max_ms!==value.row_time_max_ms||await hash(index.row_times)!==await hash(value.row_times))throw new Error('时间索引与正式观测内容不一致');}
   const canonicalRangeRef='own:observation-range:'+value.platform+':'+value.id,range=await this.raw(canonicalRangeRef);
   if(value.range_ref||range){const core=range?{version:range.version,platform:range.platform,observation_id:range.observation_id,min_ms:range.min_ms,max_ms:range.max_ms,row_times_hash:range.row_times_hash}:null;if(!range||range.version!==8||range.platform!==value.platform||range.observation_id!==value.id||value.range_ref!==canonicalRangeRef||range.min_ms!==value.row_time_min_ms||range.max_ms!==value.row_time_max_ms||range.row_times_hash!==await hash(value.row_times)||range.hash!==await hash(core))throw new Error('观测时间索引引用或内容不一致');}
    if(value.coverage?.kind==='durable_public_directory'){
     const archive=await this.raw('own:discovery-pass:'+value.platform+':'+value.coverage.discovery_pass_id),{hash:stored,...core}=archive||{},ids=Object.keys(set.refs).sort();
     if(archive?.version===10||value.coverage?.channel!==undefined){
      const snapshot=await this.get('own:snapshot:'+value.snapshot_id);if(!snapshot)throw new Error('公开列表观测的快照缺失');
      const evidence=await this.multi([...new Set(Object.values(set.refs))].map(ref=>'own:evidence:'+ref));
      const rows=snapshot.rows.map(row=>{const e=evidence.get('own:evidence:'+set.refs[row.id]);if(!e||e.id!==row.id||e.platform!==row.platform||e.work_id!==row.work_id||e.original_title!==row.original_title||e.language!==row.language)throw new Error('公开列表原文与作品身份不一致');return {...row,synopsis:e.synopsis,tags:e.tags,source_url:e.source_url};});
      await validateGoodshortApiDiscovery(value,archive,ids,await hash(core),await hash(ids),rows);
     }
     else validateDiscoveryClosure(value,archive,ids,await hash(core),await hash(ids));
    }
    return {...value,evidence_refs:structuredClone(set.refs)};
  }
  return value;
 }
 async checkedIndex(key,kind){
  const index=await this.raw(key);if(!index||index.version!==9||index.kind!==kind)throw new Error('轻量索引格式无效');
  const {hash:stored,...core}=index,prefix=kind==='count-index-v1'?'own:count-index:':'own:clock-index:';
  if(stored!==await hash(core)||key!==prefix+index.platform+':'+stored)throw new Error('轻量索引引用或哈希无效');return index;
 }
 async baselineObservation(key,physical=null){
  if(!physical){const values=await readPhysicalMany(this.db,[key]);physical=values.get(key);}if(!physical)throw new Error('基线观测记录缺失');
  // A fallback validates the complete persisted closure. Derived indexes never
  // hide a missing or corrupt record outside the displayed twenty works.
  return this.decode(key,physical);
 }
 async baselineSnapshot(id,physical=null){
  const key='own:snapshot:'+id;if(!physical){const values=await readPhysicalMany(this.db,[key]);physical=values.get(key);}if(!physical)throw new Error('基线快照记录缺失');
  return this.decode(key,physical);
 }
 async baselineKeys(current){
  const platform=current.platform,prefix='own:observation:'+platform+':',keys=new Set(),currentMin=current.row_time_min_ms??current.at_ms,currentMax=current.row_time_max_ms??current.at_ms;
  for(const hours of [1,24,168]){
   const tolerance=growthWindows[hours].tolerance,min=currentMin-hours*3600000-tolerance,max=currentMax-hours*3600000+tolerance;let after='';
   while(true){
    const rows=(await this.db.prepare("SELECT o.key FROM ranking_state o LEFT JOIN ranking_state r ON r.key='own:observation-range:'||substr(o.key,length('own:observation:')+1) WHERE o.key>=? AND o.key<? AND o.key>? AND ((COALESCE(json_extract(r.value,'$.max_ms'),json_extract(o.value,'$.row_time_max_ms'),json_extract(o.value,'$.at_ms'))>=? AND COALESCE(json_extract(r.value,'$.min_ms'),json_extract(o.value,'$.row_time_min_ms'),json_extract(o.value,'$.at_ms')-300000)<=?) OR (json_extract(o.value,'$.range_ref') IS NOT NULL AND (r.key IS NULL OR json_extract(o.value,'$.range_ref')!=r.key)) OR (r.key IS NOT NULL AND (json_extract(o.value,'$.range_ref') IS NULL OR json_extract(r.value,'$.min_ms')!=json_extract(o.value,'$.row_time_min_ms') OR json_extract(r.value,'$.max_ms')!=json_extract(o.value,'$.row_time_max_ms')))) ORDER BY o.key LIMIT 512").bind(prefix,prefix+'\uffff',after,min,max).all()).results||[];
    for(const row of rows)keys.add(row.key);if(rows.length<512)break;after=rows.at(-1).key;
   }
  }
  return [...keys].sort();
 }
 async packedSnapshot(snapshot,owner=null,at=Date.now()){
  const row_states=[],records=[],refs=[];
  for(const row of snapshot.rows){const {counter,collection,source_fields,alternate_source_displays,source_read_at,source_read_trace,episode_metadata,synopsis,...rest}=row,{value:counter_value,raw_display:counter_display,...counterMeta}=counter,{value:collection_value,raw_display:collection_display,...collectionMeta}=collection,content={...rest,counter:counterMeta,collection:collectionMeta},core={encoding:'count-fields-v1',row:content,counter_keys:Object.keys(counter),collection_keys:Object.keys(collection)},content_hash=await hash(core),content_ref='own:content:'+snapshot.platform+':'+content_hash;refs.push(content_ref);
   records.push({key:content_ref,value:{storage_version:7,content_hash,...core},ignore:true});
   const fields=source_fields?Object.fromEntries(Object.entries(source_fields).filter(([key])=>key!=='identity_read_at')):undefined;
   row_states.push({counter_value,counter_display,collection_value,collection_display,source_fields:fields,alternate_source_displays:alternate_source_displays?.map(({source_read_at,...display})=>display)});
  }
  const index_hash=await hash(refs),content_index_ref='own:content-index:'+snapshot.platform+':'+index_hash;records.push({key:content_index_ref,value:{storage_version:7,platform:snapshot.platform,index_hash,refs},ignore:true});
  const {rows,...rest}=snapshot,row_identity_hash=await hash(rows.map(r=>r.id)),countCore={version:9,kind:'count-index-v1',platform:snapshot.platform,snapshot_id:snapshot.id,fingerprint:snapshot.fingerprint,row_identity_hash,rows:countRows(rows)},count_hash=await hash(countCore),count_index_ref='own:count-index:'+snapshot.platform+':'+count_hash;
  records.push({key:count_index_ref,value:{...countCore,hash:count_hash},ignore:true});
  return {value:{...rest,storage_version:7,storage_encoding:'content-index-v1',content_index_ref,count_index_ref,row_count:rows.length,row_identity_hash,row_states},records};
 }
 async packedObservation(observation,refs,rows,owner=null,at=Date.now()){const evidence_set_hash=await hash(refs),key='own:evidence-set:'+observation.platform+':'+evidence_set_hash,{evidence_refs,...rest}=observation;
  validateObservationClocks(observation,refs);
  const range_ref='own:observation-range:'+observation.platform+':'+observation.id,range={version:8,platform:observation.platform,observation_id:observation.id,min_ms:observation.row_time_min_ms,max_ms:observation.row_time_max_ms,row_times_hash:await hash(observation.row_times)};
  const clockCore={version:9,kind:'clock-index-v1',platform:observation.platform,observation_id:observation.id,snapshot_id:observation.snapshot_id,at_ms:observation.at_ms,observed_at:observation.observed_at,row_times:observation.row_times,row_time_min_ms:observation.row_time_min_ms,row_time_max_ms:observation.row_time_max_ms},clock_hash=await hash(clockCore),clock_index_ref='own:clock-index:'+observation.platform+':'+clock_hash;
  return {value:{...rest,storage_version:7,evidence_set_ref:key,range_ref,clock_index_ref,identity_times:Object.fromEntries(rows.filter(r=>r.source_fields?.identity_read_at).map(r=>[r.id,r.source_fields.identity_read_at])),alternate_times:Object.fromEntries(rows.filter(r=>r.alternate_source_displays?.some(s=>s.source_read_at)).map(r=>[r.id,r.alternate_source_displays.map(s=>s.source_read_at||null)]))},records:[{key:range_ref,value:{...range,hash:await hash(range)},ignore:true},{key,value:{storage_version:7,evidence_set_hash,refs},ignore:true},{key:clock_index_ref,value:{...clockCore,hash:clock_hash},ignore:true}]};
 }
 async observations(platform){return (await this.get('own:observations:'+platform))||[];}
 async evidenceBatch(rows,at,owner=null){
  const refs={},records=[];
  for(const row of rows){const evidence={platform:row.platform,work_id:row.work_id,id:row.id,original_title:row.original_title,language:row.language,source_url:row.source_url,synopsis:typeof row.synopsis==='string'?row.synopsis:'',evidence_scope:row.evidence_scope||'official_synopsis',tags:row.tags||[]},fingerprint=await hash(evidence),id=row.id+':'+fingerprint.slice(0,24);refs[row.id]=id;records.push({key:'own:evidence:'+id,value:{...evidence,evidence_id:id,evidence_hash:fingerprint,first_observed_at:at},ignore:true});}
  return {refs,records};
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
  const records=[...evidence.records,...packed.records,...packedObservation.records,
   {key:'own:snapshot:'+snapshot_id,value:packed.value,ignore:true},{key:'own:observations:'+catalog.platform,value:[observationIndex(observation)],ignore:true},{key:'own:observation:'+catalog.platform+':'+observation.id,value:packedObservation.value,ignore:true},{key:'own:catalog:'+catalog.platform,value:pool,ignore:true},
   {key:'own:meta:'+catalog.platform,value:{platform:catalog.platform,last_success_at:observed_at,current_snapshot_id:snapshot_id,current_observation_id:observation.id,candidate_count:rows.length,known_work_count:rows.length,coverage:catalog.coverage,last_status:'success',last_error:null},ignore:true},
   ...entries.map(({row,entry})=>({key:'own:link:'+row.id,value:entry,ignore:true})),...(last_attempt?[{key:'own:attempt:'+catalog.platform,value:last_attempt,ignore:true}]:[]),{key:'own:seed:'+catalog.platform,value:{ready:true,real_source_at:observed_at},ignore:true},...(catalog.platform==='reelshort'?[{key:'own:seed:v4',value:{ready:true,real_source_at:observed_at},ignore:true}]:[])
  ];
  await writeLogicalRecords(this.db,records,{finalKeys:['own:snapshot:'+snapshot_id,'own:observations:'+catalog.platform,'own:observation:'+catalog.platform+':'+observation.id,'own:catalog:'+catalog.platform,'own:meta:'+catalog.platform,'own:seed:'+catalog.platform]});
 }
 async capture(catalog,at=Date.now(),owner=null,{clock=null}={}){
  const {source_archive:sceneArchive,...storedCatalog}=catalog,scene=catalog.platform==='sceneweaver';catalog=storedCatalog;
  if(!catalog.coverage?.read_complete||catalog.rows.length<(scene?1:20))throw new Error('采集范围不完整，保留旧版');
  if(!scene&&(sceneArchive||catalog.coverage?.kind===SCENE_KIND))throw new Error('AI来源契约与平台不符');
  const sceneDerived=scene?(await withSceneHashes(hashValue=>deriveSceneArchiveCore(sceneArchive,{hashValue}))).value:null;
  const rows=catalog.rows.slice().sort((a,b)=>a.id.localeCompare(b.id));
  const fingerprint=await hash(rows.map(stableCounter)),snapshot_id=catalog.platform+':'+fingerprint.slice(0,24);
  const existing=await this.get('own:snapshot:'+snapshot_id),observations=await this.observations(catalog.platform),previous=observations[0],observed_at=new Date(at).toISOString();
  const snapshot={...catalog,rows,id:snapshot_id,fingerprint,first_captured_at:existing?.first_captured_at||observed_at};
  const observation={id:crypto.randomUUID(),platform:catalog.platform,snapshot_id,observed_at,at_ms:at,candidate_count:rows.length,unchanged:previous?.snapshot_id===snapshot_id,coverage:catalog.coverage,...(scene?{min_reader:11,...sceneClockFields(sceneDerived)}:readingTimes(rows))};
  let sceneBeforePublish=null;
  if(scene){
   await validateSceneArchive(observation,sceneArchive,rows);
   const metaKey='own:meta:sceneweaver',reference=await this.get(metaKey),referenceIdentity=sceneReferenceIdentity(reference);
   let referenceFingerprint=null;
   if(referenceIdentity){
    if(await this.get('own:invalid:'+referenceIdentity.snapshot_id))throw new Error('最近AI质量参考已撤回，需先核对来源，不建立猜测基线');
    const priorObservation=await this.get('own:observation:sceneweaver:'+referenceIdentity.observation_id);
    const prior=await this.get('own:snapshot:'+referenceIdentity.snapshot_id);if(!prior)throw new Error('AI质量参考快照缺失');referenceFingerprint=prior.fingerprint;
    validateSceneReferencePair(referenceIdentity,priorObservation,prior);
    const old=new Map(prior.rows.map(row=>[row.id,row]));
    for(const row of rows){const before=old.get(row.id);if(!before||before.counter.semantic_version!==row.counter.semantic_version||before.counter.comparison_scope_hash!==row.counter.comparison_scope_hash)continue;
     if(row.counter.value<before.counter.value)throw new Error('同成员公开计数合计回退，保留上次成功观测');
     const components=new Map(before.source_fields.episode_counters.map(c=>[c.publication_id,c.value]));for(const c of row.source_fields.episode_counters)if(c.value<components.get(c.publication_id))throw new Error('公开单集计数回退，保留上次成功观测');
    }
   }
   sceneBeforePublish=async()=>{
    if(!await projectionIntegrityAvailable(this.db))throw new Error('AI正式数据变更保护缺失');
    const revision=(await this.get('own:projection-revision:sceneweaver'))??0;
    if(!Number.isSafeInteger(revision)||revision<0)throw new Error('AI正式数据变更版本无效');
    const meta=await this.get(metaKey),actual=sceneReferenceIdentity(meta);
    if(JSON.stringify(actual)!==JSON.stringify(referenceIdentity))throw new Error('AI质量参考代际已改变');
    if(referenceIdentity){
     if(await this.get('own:invalid:'+referenceIdentity.snapshot_id))throw new Error('AI质量参考在保存前已撤回');
     const observation=await this.get('own:observation:sceneweaver:'+referenceIdentity.observation_id);
     const current=await this.get('own:snapshot:'+referenceIdentity.snapshot_id);
     if(!current||current.fingerprint!==referenceFingerprint)throw new Error('AI质量参考在保存前已改变');
     validateSceneReferencePair(referenceIdentity,observation,current);
    }
    if(((await this.get('own:projection-revision:sceneweaver'))??0)!==revision||!await projectionIntegrityAvailable(this.db))throw new Error('AI保存依赖核对期间正式数据或保护改变');
    return {platform:'sceneweaver',revision};
   };
  }
  let qualityReferences=null;
  if(catalog.coverage?.channel!==undefined||rows.some(row=>row.counter?.semantic_version===GOODSHORT_API_SEMANTIC)){
   observation.min_reader=10;
   const archive=await this.raw('own:discovery-pass:'+catalog.platform+':'+catalog.coverage.discovery_pass_id),{hash:stored,...core}=archive||{},ids=rows.map(row=>row.id).sort();
   await validateGoodshortApiDiscovery(observation,archive,ids,await hash(core),await hash(ids),rows);
   qualityReferences=archive.comparison_refs;
  }
  const evidence=await this.evidenceBatch(rows,observed_at,owner);observation.evidence_refs=evidence.refs;
  // Content may be reused; observed_at always represents this real successful read.
  const retained=[observation,...observations].filter(o=>at-o.at_ms<=15*86400000).slice(0,80).map(observationIndex);
  if(!await this.get('own:archive:migrated:'+catalog.platform)){
   const migrationKey='own:archive:migrated:'+catalog.platform;
   await writeLogicalRecords(this.db,[...observations.map(o=>({key:'own:observation:'+catalog.platform+':'+o.id,value:o,ignore:true})),{key:migrationKey,value:{ready:true}}],{owner,at,clock,finalKeys:[migrationKey]});
  }
  const pool=(await this.get('own:catalog:'+catalog.platform))||{},nextPool={...pool};
  for(const row of rows)nextPool[row.id]={...row,last_seen_at:observed_at,first_seen_at:pool[row.id]?.first_seen_at||observed_at};
  const packed=await this.packedSnapshot(snapshot,owner,at),packedObservation=await this.packedObservation(observation,evidence.refs,rows,owner,at);
  const snapshotKey='own:snapshot:'+snapshot_id,observationKey='own:observation:'+catalog.platform+':'+observation.id,recentKey='own:observations:'+catalog.platform,poolKey='own:catalog:'+catalog.platform,metaKey='own:meta:'+catalog.platform;
  const sceneArchiveKey=scene?'own:discovery-pass:sceneweaver:'+sceneArchive.id:null;
  // A range points directly at its observation, unlike reusable content/index
  // blobs. Publish it in the same final transaction so a rejected writer cannot
  // leave a dangling formal range that blocks an otherwise sound backup.
  const rangeKey=packedObservation.value.range_ref;
  const written=await writeLogicalRecords(this.db,[...evidence.records,...packed.records,...packedObservation.records,...(scene?[{key:sceneArchiveKey,value:sceneArchive,ignore:true}]:[]),{key:snapshotKey,value:packed.value,ignore:true},{key:observationKey,value:packedObservation.value,ignore:true},{key:recentKey,value:retained},{key:poolKey,value:nextPool},{key:metaKey,value:{platform:catalog.platform,last_success_at:observed_at,current_snapshot_id:snapshot_id,current_observation_id:observation.id,candidate_count:rows.length,known_work_count:Object.keys(nextPool).length,coverage:catalog.coverage,last_status:'success',last_error:null}}],{owner,at,clock,finalKeys:[...(scene?[sceneArchiveKey]:[]),rangeKey,snapshotKey,observationKey,recentKey,poolKey,metaKey],trackKeys:[poolKey],beforePublish:sceneBeforePublish||(qualityReferences?()=>validateGoodshortComparisonReferences(this,qualityReferences):null)});
   const projection_warnings=[],maintenance_warnings=[];
   try{await pruneMutableChunks(this.db,poolKey,written.roots.get(poolKey),{owner,at:clock?clock():at});}catch{maintenance_warnings.push({phase:'catalog_prune',code:'OPTIONAL_CLEANUP_UNAVAILABLE'});}
   const projection_ready=owner?await this.buildLatestProjection(catalog.platform,observation.id,snapshot_id,owner,{clock,at,onWarning:warning=>projection_warnings.push(warning)}):false;
   return {observation,snapshot,reused_content:!!existing,projection_ready,projection_warnings,maintenance_warnings};
 }
 async verifyProjectionMappings(platform){
  const readings=[...(this.projectionReads||new Map())].filter(([key])=>protectedLogicalKey(key)),keys=readings.map(([,reading])=>chunkOwnerKey(reading.root.namespace)),owners=await this.multi(keys);
  for(let i=0;i<readings.length;i++){
   const [key,reading]=readings[i],owner=owners.get(keys[i]),actual=[...reading.keys].sort(),declared=Array.isArray(owner?.live_keys)?owner.live_keys.slice().sort():null;
   if(!owner||owner.version!==9||owner.logical_key!==key||owner.platform!==platform||owner.protected!==true||!declared||new Set(declared).size!==declared.length||JSON.stringify(actual)!==JSON.stringify(declared))throw new Error('正式分块缺少完整的缓存失效保护');
  }
 }
  async buildLatestProjection(platform,observationId,snapshotId,owner,{clock=null,at=Date.now(),onWarning=null}={}){
  const now=()=>clock?clock():at,buildId=crypto.randomUUID(),buildKey='own:projection-build:'+platform,headerKey='own:projection:'+platform,revisionKey='own:projection-revision:'+platform;
   let phase='integrity',created=false;
   const warn=(stage,error)=>{const code=typeof error?.code==='string'&&/^[A-Z0-9_]{1,80}$/.test(error.code)?error.code:'OPTIONAL_PROJECTION_UNAVAILABLE';try{onWarning?.({phase:stage,code});}catch{/* Diagnostics cannot alter a committed observation. */}};
  try{
    if(!await projectionIntegrityAvailable(this.db)){warn(phase,{code:'PROJECTION_PROTECTION_UNAVAILABLE'});return false;}
    phase='latch';const result=await this.statement(buildKey,{id:buildId,platform,observation_id:observationId,snapshot_id:snapshotId,job_id:owner.id,started_at:new Date(now()).toISOString()},false,owner,now()).run();if(!(result.meta?.changes>0))return false;created=true;
    phase='revision';
   const revision=(await this.get(revisionKey))??0;if(!Number.isSafeInteger(revision)||revision<0)throw new Error('榜单变更版本无效');
   const reader=new OwnedStore(this.db);reader.projectionReads=new Map();
    phase='formal_read';
   const model=await reader.board(platform,{observationId,_returnModel:true});
   if(!model.current||model.current.id!==observationId||model.snapshot.id!==snapshotId)return false;
    phase='mapping';
   await reader.verifyProjectionMappings(platform);
    phase='render';
   const records=[],view_refs={};
   for(const sort of ['cumulative','1h','24h','168h']){
    const rendered=renderBoardModel(model,{sort}),value={...rendered,meta:null,rows:rendered.rows.map(row=>({...row,entry:null})),verified_link_count:0},key='own:view:'+platform+':'+sort;
    view_refs[sort]={key,hash:await hash(value)};records.push({key,value,inlineBytes:8192});
   }
   const core={version:9,kind:'current-ranking-views-v1',rules:PROJECTION_RULES,platform,observation_id:observationId,snapshot_id:snapshotId,revision,view_refs,observed_at:model.current.observed_at,generated_at:new Date(now()).toISOString(),validation_scope:'complete persisted cohort and referenced baseline records'},header={...core,hash:await hash(core)};
   records.push({key:headerKey,value:header});
   const cacheOwner={...owner,projection:{observation_id:observationId,snapshot_id:snapshotId,revision,build_id:buildId}},keys=records.map(record=>record.key);
    phase='write';
   const written=await writeLogicalRecords(this.db,records,{owner:cacheOwner,at:now(),clock:now,finalKeys:keys,trackKeys:keys});
    phase='prune';
   for(const [key,current]of written.roots)await pruneMutableChunks(this.db,key,current,{owner,at:now()});
   return true;
   }catch(error){
    if(error.code==='PROJECTION_STALE')return false;
    // A failed D1 operation does not establish data corruption. Confirmed
    // missing/invalid identities, hashes and references remain hard failures.
    const operationFailure=/^D1[_ :]|SQLITE_(?:BUSY|LOCKED|IOERR|FULL)|\b(?:timeout|timed out|overloaded)\b/i.test((String(error?.code||'')+' '+String(error?.message||'')).trimStart());
    if(phase==='formal_read'&&!operationFailure)throw error;
    warn(phase,error);return false;
   }
   finally{if(created)try{await this.db.prepare("DELETE FROM ranking_state WHERE key=? AND json_extract(value,'$.id')=?").bind(buildKey,buildId).run();}catch(error){warn('cleanup',error);}}
 }
 async projectedBoard(platform,{sort='cumulative',limit=20}={}){
  // Series membership depends on every current publication and verified entry.
  // The generic cached view has no complete link-dependency signature yet.
  // Use the full validated cohort for this source so warm cache cannot retain
  // an obsolete AI decision after entry/media verification changes.
  if(platform==='sceneweaver')return null;
  if(!['cumulative','1h','24h','168h'].includes(sort)||!await projectionIntegrityAvailable(this.db))return null;
  let header;try{header=await this.get('own:projection:'+platform);}catch{return null;}if(!header)return null;
  const {hash:stored,...core}=header;
  if(header.version!==9||header.kind!=='current-ranking-views-v1'||header.rules!==PROJECTION_RULES||header.platform!==platform||stored!==await hash(core))return null;
  const meta=await this.get('own:meta:'+platform),revision=(await this.get('own:projection-revision:'+platform))??0;
  if(revision!==header.revision||meta?.current_observation_id!==header.observation_id||meta?.current_snapshot_id!==header.snapshot_id)return null;
  const ref=header.view_refs?.[sort];if(!ref||ref.key!=='own:view:'+platform+':'+sort)return null;
  let value;try{value=await this.get(ref.key);}catch{return null;}
  if(!value||await hash(value)!==ref.hash||value.platform!==platform||value.sort!==sort||value.observation_id!==header.observation_id||value.snapshot_id!==header.snapshot_id||!Array.isArray(value.rows)||value.rows.length>20)return null;
  const count=Math.max(1,Math.min(20,limit)),selected=value.rows.slice(0,count),links=await this.links(selected),rows=selected.map(row=>{
   const link=links.get('own:link:'+row.id),same=entryMatchesRow(row,link);
   return {...row,entry:same?link:null};
  });
  // These reads may race another writer. Re-check the immutable generation and
  // mutation epoch before returning any rows from the derived view.
  const latest=await this.get('own:meta:'+platform),latestRevision=(await this.get('own:projection-revision:'+platform))??0;
  if(latestRevision!==revision||latest?.current_observation_id!==header.observation_id||latest?.current_snapshot_id!==header.snapshot_id||!await projectionIntegrityAvailable(this.db))return null;
  return {...value,meta:latest,rows,history:await this.history(platform),verified_link_count:rows.filter(row=>row.entry?.status==='verified').length,ranking_completeness:{...value.ranking_completeness,has_twenty_rows:rows.length>=20},comparison:value.comparison?{...value.comparison,top_count:rows.length,complete_top20:rows.length>=20&&value.ranking_completeness.complete_captured_scope_top20}:null};
 }
 async links(rows){return this.multi(rows.map(r=>'own:link:'+r.id));}
 async saveLinks(entries){if(entries.length)await this.db.batch(entries.map(({row,entry})=>this.statement('own:link:'+row.id,entry)));}
 async saveLinksOwned(job,entries,at=Date.now()){
  const statements=entries.map(({row,entry})=>this.statement('own:link:'+row.id,entry,false,job,at));
  const results=entries.length?await this.db.batch(statements):[];
  if(results.some(result=>result.meta?.changes===0))throw new Error('任务写入权已过期，未覆盖新缓存');
 }
 async fail(platform,message,at=Date.now(),owner=null){const current=await this.get('own:meta:'+platform)||{platform};await this.statement('own:meta:'+platform,{...current,last_status:'failed',last_error:String(message).slice(0,200),last_attempt_at:new Date(at).toISOString()},false,owner,at).run();}
 async board(platform,{sort='cumulative',search='',language='all',content='all',limit=20,observationId=null,_returnModel=false,_current=null,_snapshot=null,_observations=null,_links=null,_evidence=null,_meta=null,_skipGrowth=false}={}){
  if(content==='all'&&!_returnModel&&!_current&&!observationId&&!search&&language==='all'&&limit<=20){const projected=await this.projectedBoard(platform,{sort,limit});if(projected)return projected;}
  const skipGrowth=_skipGrowth||(sort==='cumulative'&&!_returnModel);
  const meta=_meta||await this.get('own:meta:'+platform),recent=_observations||await this.observations(platform),observations=skipGrowth?[]:recent;
  const id=observationId||_current?.id||meta?.current_observation_id||recent[0]?.id,current=_current||(id?(await this.get('own:observation:'+platform+':'+id)||recent.find(o=>o.id===id&&!o.index_only)):null);
  if(observationId&&!current)throw new Error('指定的观测记录不存在');
   if(!current)return {...renderBoardModel({platform,meta:meta||null,current:{id:null,snapshot_id:null,observed_at:null},snapshot:{rows:[]},decorated:[],currentMin:0,currentMax:0},{sort,search,language,content,limit}),coverage:null,baseline_status:'等待首次采集'};
  const savedSnapshot=_snapshot||await this.get('own:snapshot:'+current.snapshot_id);
  if(!savedSnapshot)throw new Error('观测内容缺失');
  const snapshot={...savedSnapshot,coverage:current.coverage||savedSnapshot.coverage};
  const invalid=await this.get('own:invalid:'+snapshot.id);
  if(invalid)return {platform,meta,rows:[],observed_at:current.observed_at,observation_id:current.id,history:await this.history(platform),candidate_count:0,eligible_count:0,filtered_count:0,verified_link_count:0,sort,coverage:snapshot.coverage,metric:snapshot.metric,baseline_status:'这份测试榜已撤回：'+invalid.reason,invalid_reason:invalid.reason};
  const comparable=new Map(observations.filter(o=>!o.index_only).map(o=>[o.id,o])),wanted=observations.filter(o=>!o.index_only&&o.id!==current.id).map(o=>o.snapshot_id);comparable.set(current.id,current);
  const currentTimes=Object.values(current.row_times||{}).map(Date.parse),currentMin=current.reading_schema===SCENE_READING?current.row_time_min_ms:currentTimes.length?Math.min(...currentTimes):current.at_ms,currentMax=current.reading_schema===SCENE_READING?current.row_time_max_ms:currentTimes.length?Math.max(...currentTimes):current.at_ms;
  const archiveKeys=skipGrowth?[]:await this.baselineKeys({...current,row_time_min_ms:currentMin,row_time_max_ms:currentMax}),archiveValues=await readPhysicalMany(this.db,archiveKeys);
  for(const key of archiveKeys){const o=await this.baselineObservation(key,archiveValues.get(key));comparable.set(o.id,o);wanted.push(o.snapshot_id);}
  const ids=[...new Set(wanted)],values=await readPhysicalMany(this.db,ids.map(id=>'own:snapshot:'+id)),invalidBaselines=await this.multi(ids.map(id=>'own:invalid:'+id)),snapshots=new Map();
  for(const id of ids)if(!invalidBaselines.has('own:invalid:'+id)){const value=await this.baselineSnapshot(id,values.get('own:snapshot:'+id));value.rows_by_id??=new Map(value.rows.map(row=>[row.id,row]));snapshots.set(id,value);}
  const linkValues=_links||await this.links(snapshot.rows);
  const evidenceValues=_evidence||await this.multi([...new Set([...comparable.values()].flatMap(observation=>Object.values(observation.evidence_refs||{})))].map(id=>'own:evidence:'+id));
  for(const observation of comparable.values())if(observation.id!==current.id&&observation.storage_version===7){const baseline=snapshots.get(observation.snapshot_id);if(!baseline)continue;for(const row of baseline.rows){const evidence=evidenceValues.get('own:evidence:'+observation.evidence_refs?.[row.id]);if(!evidence||evidence.id!==row.id||evidence.platform!==row.platform||evidence.work_id!==row.work_id||evidence.original_title!==row.original_title||evidence.language!==row.language)throw new Error('基线观测原文证据缺失或身份不符');}}
  const decorated=snapshot.rows.map(row=>{
   const evidence=evidenceValues.get('own:evidence:'+current.evidence_refs?.[row.id]),valid=evidence?.id===row.id&&evidence.platform===row.platform&&evidence.work_id===row.work_id&&evidence.original_title===row.original_title&&evidence.language===row.language;
   if(current.storage_version===7&&!valid)throw new Error('当前观测原文证据缺失或身份不符');
   const content=valid?{...row,synopsis:evidence.synopsis,tags:evidence.tags,source_url:evidence.source_url,evidence_scope:evidence.evidence_scope,evidence_id:evidence.evidence_id,evidence_observed_at:current.row_times?.[row.id]||current.observed_at}:{...row,evidence_id:null,evidence_observed_at:snapshot.first_captured_at,evidence_legacy:true};
   const link=linkValues.get('own:link:'+row.id),same=entryMatchesRow(row,link,current.entry_metadata?.[row.id]),source_read_at=current.row_times?.[row.id]||current.observed_at,rowAt=Date.parse(source_read_at),source_fields=current.identity_times?.[row.id]?{...row.source_fields,identity_read_at:current.identity_times[row.id]}:row.source_fields,alternate_source_displays=row.alternate_source_displays?.map((display,i)=>({...display,...(current.alternate_times?.[row.id]?.[i]?{source_read_at:current.alternate_times[row.id][i]}:{})}));
   if((row.counter.semantic_version===platform+'.viewCount.work-detail-public-v1'||row.counter.semantic_version===GOODSHORT_API_SEMANTIC)&&(current.reading_schema!=='official-record-v1'||current.read_traces?.[row.id]?.source_url!==row.source_url))throw new Error('新计数字段缺少同出处读取证据');
   return {...content,...referenceTitle(row),source_fields,alternate_source_displays,source_read_at,source_read_trace:current.read_traces?.[row.id],...(current.entry_metadata?{episode_metadata:current.entry_metadata[row.id]??null}:{}),growth_1h:skipGrowth?{value:null,reason:'切换滚动一小时榜查看',baseline_at:null}:observedGrowth(row,[...comparable.values()],snapshots,rowAt,1),growth_24h:skipGrowth?{value:null,reason:'切换滚动24小时榜查看',baseline_at:null}:observedGrowth(row,[...comparable.values()],snapshots,rowAt,24),growth_168h:skipGrowth?{value:null,reason:'切换滚动7天榜查看',baseline_at:null}:observedGrowth(row,[...comparable.values()],snapshots,rowAt,168),entry:same?link:null,total_display:row.counter.precision==='display_rounded'?row.counter.raw_display+'（约）':formatOwnedCount(row.counter.value),collection_display:formatOwnedCount(row.collection.value)};
  });
  const model={platform,meta,current,snapshot,decorated,currentMin,currentMax,links:linkValues};
  if(_returnModel)return model;
  return renderBoardModel(model,{sort,search,language,content,limit,history:await this.history(platform)});
 }
 async recent(platform,at=Date.now()){
  const archived=(await this.db.prepare("SELECT json_object('id',json_extract(value,'$.id'),'platform',json_extract(value,'$.platform'),'snapshot_id',json_extract(value,'$.snapshot_id'),'observed_at',json_extract(value,'$.observed_at'),'at_ms',json_extract(value,'$.at_ms'),'candidate_count',json_extract(value,'$.candidate_count'),'unchanged',json_extract(value,'$.unchanged')) AS value FROM ranking_state WHERE key LIKE ? AND json_extract(value,'$.at_ms') BETWEEN ? AND ?").bind('own:observation:'+platform+':%',at-3600000,at).all()).results.map(r=>JSON.parse(r.value));
  const recent=(await this.observations(platform)).filter(o=>o.at_ms>=at-3600000&&o.at_ms<=at),within=[...new Map([...archived,...recent].map(o=>[o.id,o])).values()].sort((a,b)=>b.at_ms-a.at_ms),invalid=await this.multi([...new Set(within.map(o=>'own:invalid:'+o.snapshot_id))]),observations=within.filter(o=>!invalid.has('own:invalid:'+o.snapshot_id));
  return {observations:observations.slice(0,40).map(observationView),successful_reads:observations.length,window_start:new Date(at-3600000).toISOString(),window_end:new Date(at).toISOString()};
 }
 async history(platform,before=Number.MAX_SAFE_INTEGER,limit=80,beforeId=null){
  const boundary=beforeId===null?"json_extract(value,'$.at_ms')<?":"(json_extract(value,'$.at_ms')<? OR (json_extract(value,'$.at_ms')=? AND json_extract(value,'$.id')>?))",params=beforeId===null?[before]:[before,before,beforeId];
  const archived=(await this.db.prepare("SELECT json_object('id',json_extract(value,'$.id'),'platform',json_extract(value,'$.platform'),'snapshot_id',json_extract(value,'$.snapshot_id'),'observed_at',json_extract(value,'$.observed_at'),'at_ms',json_extract(value,'$.at_ms'),'candidate_count',json_extract(value,'$.candidate_count'),'unchanged',json_extract(value,'$.unchanged')) AS value FROM ranking_state WHERE key LIKE ? AND "+boundary+" ORDER BY json_extract(value,'$.at_ms') DESC,json_extract(value,'$.id') ASC LIMIT ?").bind('own:observation:'+platform+':%',...params,limit).all()).results.map(r=>JSON.parse(r.value));
  const recent=(await this.observations(platform)).filter(o=>o.at_ms<before||(beforeId!==null&&o.at_ms===before&&o.id>beforeId)),rows=[...new Map([...archived,...recent].map(o=>[o.id,o])).values()].sort((a,b)=>b.at_ms-a.at_ms||(a.id<b.id?-1:a.id>b.id?1:0)).slice(0,limit),invalid=await this.multi([...new Set(rows.map(r=>'own:invalid:'+r.snapshot_id))]);
  return rows.map(r=>observationView({...r,...(invalid.has('own:invalid:'+r.snapshot_id)?{invalid_reason:invalid.get('own:invalid:'+r.snapshot_id).reason}:{})}));
 }
 async acquire(platform,at=Date.now(),duration=120000,{scheduled=false,platforms}={}){
  const token=crypto.randomUUID(),key='own:lease:'+platform;
  const result=await this.db.prepare("INSERT INTO ranking_state(key,value) SELECT ?,? WHERE "+('1'+scheduleWriteGuard({mode:scheduled?'scheduled':'manual',platform,platforms}))+" ON CONFLICT(key) DO UPDATE SET value=excluded.value WHERE json_extract(ranking_state.value,'$.until')<=?").bind(key,JSON.stringify({token,until:at+duration}),at).run();
  return result.meta?.changes===0?null:token;
 }
 async startJob(job,at=Date.now()){
  const condition="EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.token')=? AND json_extract(value,'$.until')>?)"+scheduleWriteGuard(job),results=await this.db.batch([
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

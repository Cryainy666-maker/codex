// Stateful API traversal; all I/O is injected and must retain the engine's writer guard.
import {GOODSHORT_API,CHANNEL,SEMANTIC,goodshortHash,goodshortQueryHash,apiPageKey,parseGoodshortApiPage,goodshortApiRow,buildGoodshortComparisonRefs,goodshortPageComparisonRefs,validateGoodshortComparisonRefs,validateGoodshortApiGroup,validateGoodshortApiDiscovery} from './goodshort-api-schema.mjs';
const PASS_KEY='own:catalog-pass:goodshort',SPAN_MS=1200000;
const iso=value=>new Date(value).toISOString(),clone=value=>structuredClone(value),same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const err=message=>new Error('GoodShort API：'+message);
export function goodshortApiPassSummary(pass){const d=pass.discovery,m=pass.measurement;return {pass_id:pass.id,platform:'goodshort',channel:CHANNEL,stage:d.complete?'measuring':'discovery',pages_read:m.page_cursor,total_pages:d.reported_pages,source_reported_total:d.reported_total,discovered_registry_count:m.ids.length,current_scope_count:m.ids.length,measured_count:m.cursor,measure_target:d.reported_total,discovery_complete:d.complete,source_movement:d.source_movement,next_page:m.next_page,started_at:pass.started_at,measurement_started_at:m.started_at,last_error:pass.last_error||null,budget_until:pass.budget_until||null,invalidated:!!pass.invalidated};}
async function startPass(previous,options,at,query_hash){
 const comparison_refs=options.readComparisonRefs?clone(await options.readComparisonRefs()):buildGoodshortComparisonRefs(options.readComparisonReference?await options.readComparisonReference():null),id=crypto.randomUUID(),measurementId=crypto.randomUUID(),discoveryId=crypto.randomUUID();
 validateGoodshortComparisonRefs(comparison_refs);
 const abandoned=[...(previous?.abandoned_measurements||[])];if(previous?.measurement&&!previous.measurement.archive_observation_id)abandoned.push({id:previous.measurement.id,started_at:previous.measurement.started_at,cursor:previous.measurement.cursor,reason:previous.version!==10||previous.channel!==CHANNEL?'source_channel_changed':previous.invalidated?'invalidated_measurement':'completed_or_expired_measurement',ended_at:iso(at)});
 return {version:10,id,platform:'goodshort',channel:CHANNEL,query_hash,started_at:iso(at),registry:{},discovery:{id:discoveryId,started_at:iso(at),next_page:1,pages:{},seen_ids:[],complete:false,reported_pages:null,reported_total:null,selector:'ENGLISH:POPULAR',source_movement:false},measurement:{id:measurementId,started_at:iso(at),ids:[],cursor:0,page_cursor:0,next_page:1,scope_hash:await goodshortHash([]),query_hash,stage_encoding:'api-pages-v10',comparison_refs},...(abandoned.length?{abandoned_measurements:abandoned.slice(-20)}:{})};
}
async function readGroups(io,keys){if(!keys.length)return new Map();if(io.readMany){const result=await io.readMany(keys);if(!(result instanceof Map))throw err('readMany 必须返回 Map');return result;}return new Map(await Promise.all(keys.map(async key=>[key,await io.read(key)])));}
async function validateProgress(pass,io){
 const d=pass.discovery,m=pass.measurement;
 if(pass.version!==10||pass.platform!=='goodshort'||pass.channel!==CHANNEL||m?.stage_encoding!=='api-pages-v10'||pass.query_hash!==m.query_hash||!Number.isSafeInteger(m.page_cursor)||m.page_cursor<0||!Number.isSafeInteger(m.cursor)||!Array.isArray(m.ids)||!same(m.ids,m.ids.slice().sort())||!same(d.seen_ids,m.ids)||Object.keys(d.pages).length!==m.page_cursor||m.cursor!==m.ids.length||m.scope_hash!==await goodshortHash(m.ids)||m.next_page!==(d.complete?null:m.page_cursor+1)||d.next_page!==m.next_page||!Number.isFinite(Date.parse(m.started_at))||d.started_at!==m.started_at||pass.started_at!==m.started_at)throw err('已保存 pass 页游标、测量时钟或精确范围损坏');
 validateGoodshortComparisonRefs(m.comparison_refs);const groups=await readGroups(io,Array.from({length:m.page_cursor},(_,i)=>apiPageKey(m.id,i+1))),union=[];
 for(let p=1;p<=m.page_cursor;p++){
  const key=apiPageKey(m.id,p),group=groups.get(key),description=d.pages[String(p)];if(!group||!description)throw err('已保存 pass 缺少已承诺页组');await validateGoodshortApiGroup(group,pass);
  if(group.page_no!==p||description.group_hash!==group.hash||description.page_key!==key||!same(description,pageDescription(group,key)))throw err('已保存页组与 pass 描述符不符');union.push(...group.ids);
 }
 if(new Set(union).size!==union.length||!same(union.slice().sort(),m.ids)||m.cursor===0&&(d.reported_total!==null||d.reported_pages!==null)||m.cursor>0&&(m.cursor>d.reported_total||m.page_cursor>d.reported_pages))throw err('已保存页组并集重复或范围缺失');return groups;
}
function pageDescription(group,key){return {page_no:group.page_no,ids:group.ids,trace:group.trace,reported_total:group.reported_total,reported_pages:group.reported_pages,payload:group.payload,request_body_sha256:group.request_body_sha256,scope_hash:group.scope_hash,group_hash:group.hash,page_key:key};}
export async function collectGoodshortApiCatalog(options={}){
 const io=options.passIO,read=options.readGoodshortApiPage,clock=options.clock||Date.now,start=clock(),budget=Math.max(1000,options.catalogBudgetMs||24000),query_hash=await goodshortQueryHash();
 if(!io||typeof io.read!=='function'||typeof io.save!=='function'||typeof io.heartbeat!=='function'||typeof read!=='function')throw err('需要有权 passIO 和已计预算的 API reader');
 let pass=await io.read(PASS_KEY),oldGeneration=pass?.generation||null;
 if(pass?.platform&&pass.platform!=='goodshort')throw err('来源 pass 身份不符');
 if(pass&&(![6,7,8,9,10].includes(pass.version)||pass.version===10&&(pass.channel!==CHANNEL||pass.query_hash!==query_hash)))throw err('未知 pass 版本、API 渠道或固定查询');
 const validVersion=pass?.version===10&&pass.channel===CHANNEL&&pass.query_hash===query_hash;
 if(!pass||!validVersion||pass.invalidated||pass.measurement?.completed_at||clock()-Date.parse(pass.measurement?.started_at)>SPAN_MS)pass=await startPass(pass,options,clock(),query_hash);
 let groups;
 try{groups=await validateProgress(pass,io);}catch(error){error.api_progress_invalid=true;throw error;}
 pass.generation=crypto.randomUUID();delete pass.last_error;delete pass.budget_until;
 await io.save(pass,[],oldGeneration);
 const save=records=>io.save(pass,records||[],pass.generation);
 const checkpoint=()=>{const error=err('官方完整查询正在分段采集');error.durable_checkpoint=goodshortApiPassSummary(pass);throw error;};
 let inSave=false;
 try{
  const m=pass.measurement,d=pass.discovery;
  await options.validateComparisonReferences?.(m.comparison_refs);
  while(!d.complete){
   if(clock()-start+9000>budget)checkpoint();
   if(clock()-Date.parse(m.started_at)>SPAN_MS){pass.invalidated=true;throw err('测量超过20分钟，下轮从首目录重读');}
   await io.heartbeat();const page=m.next_page,record=await read(page);await io.heartbeat();await options.validateComparisonReferences?.(m.comparison_refs);
   let parsed;try{parsed=await parseGoodshortApiPage(record,page);}catch(error){pass.invalidated=true;throw error;}
   if(clock()-Date.parse(m.started_at)>SPAN_MS||Date.parse(record.trace.response_completed_at)-Date.parse(m.started_at)>SPAN_MS){pass.invalidated=true;throw err('响应返回时采集窗口已过期');}
   if(d.reported_total!==null&&d.reported_total!==parsed.meta.reported_total||d.reported_pages!==null&&d.reported_pages!==parsed.meta.reported_pages){d.source_movement=true;pass.invalidated=true;throw err('本轮 total/pages 改变，保留上一成功');}
   const seen=new Set(m.ids);if(parsed.rows.some(row=>seen.has(row.id))){d.source_movement=true;pass.invalidated=true;throw err('跨页出现重复作品，本轮不生成正式归档');}
   const missing=parsed.rows.map(row=>row.id).filter(id=>!Object.hasOwn(m.comparison_refs.by_id,id));
   if(missing.length&&options.resolveMissingComparisonRefs){
    const added=await options.resolveMissingComparisonRefs(missing,clone(m.comparison_refs.anchor));validateGoodshortComparisonRefs(added);
    if(!same(added.anchor,m.comparison_refs.anchor)||Object.keys(added.by_id).some(id=>!missing.includes(id))){pass.invalidated=true;throw err('补充质量引用越过本轮冻结上下文或作品范围');}
    let by_id={...m.comparison_refs.by_id,...added.by_id};
    if(Object.keys(by_id).length>GOODSHORT_API.max_records){const needed=new Set([...m.ids,...parsed.rows.map(row=>row.id)]);by_id=Object.fromEntries(Object.entries(by_id).filter(([id])=>needed.has(id)));}
    if(Object.keys(by_id).length>GOODSHORT_API.max_records){pass.invalidated=true;throw err('本轮完整集合的质量引用超过支持上限，未截断候选');}
    if(Object.keys(added.by_id).length||Object.keys(by_id).length!==Object.keys(m.comparison_refs.by_id).length)m.comparison_refs={...m.comparison_refs,by_id};
    validateGoodshortComparisonRefs(m.comparison_refs);await options.validateComparisonReferences?.(m.comparison_refs);
   }
   const rows=parsed.raw_records.map((raw,i)=>goodshortApiRow(raw,i,page,parsed.trace,m.comparison_refs)),entries=await Promise.all(rows.map(async(row,ordinal)=>({ordinal,id:row.id,hash:await goodshortHash(row),row}))),ids=rows.map(row=>row.id);
   const group={version:10,platform:'goodshort',channel:CHANNEL,pass_id:m.id,discovery_id:d.id,query_hash,page_no:page,...parsed.meta,payload:parsed.payload,request_body_sha256:parsed.request_body_sha256,ids,scope_hash:await goodshortHash(ids.slice().sort()),comparison_refs:goodshortPageComparisonRefs(m.comparison_refs,ids),rows:entries,raw_records:parsed.raw_records,trace:parsed.trace};group.hash=await goodshortHash(group);
   d.reported_total=parsed.meta.reported_total;d.reported_pages=parsed.meta.reported_pages;
   // Compute the new state locally; it becomes durable only with this group's guarded save.
   m.ids=[...m.ids,...ids].sort();m.cursor=m.ids.length;m.scope_hash=await goodshortHash(m.ids);m.page_cursor=page;m.next_page=page===d.reported_pages?null:page+1;d.next_page=m.next_page;d.seen_ids=m.ids.slice();d.pages[String(page)]=pageDescription(group,apiPageKey(m.id,page));d.complete=m.next_page===null;
   for(const row of rows)pass.registry[row.id]={id:row.id,platform:'goodshort',work_id:row.work_id,language:row.language,original_title:row.original_title,candidate_url:row.candidate_url,source_language:'ENGLISH',discovery_source_url:GOODSHORT_API.url,discovery_read_at:row.source_read_at};
   await validateGoodshortApiGroup(group,pass);inSave=true;await save([{key:apiPageKey(m.id,page),value:group}]);inSave=false;groups.set(apiPageKey(m.id,page),group);
   if(!d.complete)await (options.sleeper||((ms)=>new Promise(resolve=>setTimeout(resolve,ms))))(150);
  }
  if(m.ids.length!==d.reported_total||m.page_cursor!==d.reported_pages)throw err('已读完整页集合与精确 total 不符');
  const allRows=[],archivePages={};for(let p=1;p<=d.reported_pages;p++){const group=groups.get(apiPageKey(m.id,p));if(!group)throw err('正式封存缺页组');archivePages[String(p)]=group;for(const entry of group.rows)allRows.push(entry.row);}
  allRows.sort((a,b)=>a.id.localeCompare(b.id));if(!same(allRows.map(row=>row.id),m.ids))throw err('最终 snapshot 排序身份与精确范围不符');
  const times=allRows.map(row=>Date.parse(row.source_read_at)),span=Math.max(...times)-Math.min(...times);if(span>SPAN_MS||clock()-Date.parse(m.started_at)>SPAN_MS){pass.invalidated=true;throw err('真实字段时钟或采集完成跨度超过20分钟');}
  const currentIds=new Set(m.ids);if(Object.keys(m.comparison_refs.by_id).some(id=>!currentIds.has(id)))m.comparison_refs={...m.comparison_refs,by_id:Object.fromEntries(Object.entries(m.comparison_refs.by_id).filter(([id])=>currentIds.has(id)))};
  await options.validateComparisonReferences?.(m.comparison_refs);
  m.completed_at=iso(clock());d.completed_at=m.completed_at;
  const archive={version:10,min_reader:10,platform:'goodshort',id:d.id,channel:CHANNEL,query_hash,measurement_id:m.id,comparison_refs:clone(m.comparison_refs),discovery:{...clone(d),pages:clone(archivePages)}};archive.hash=await goodshortHash(archive);
  const coverage={kind:'durable_public_directory',version:10,channel:CHANNEL,query_hash,query_scope:'ENGLISH:POPULAR',label:'官方公开热门查询逐页原始整数',read_complete:true,candidate_count:allRows.length,declared_scope_count:m.ids.length,measured_count:allRows.length,discovered_registry_count:m.ids.length,pages_read:m.page_cursor,total_pages:d.reported_pages,total_declared:d.reported_total,source_movement:false,public_directory_complete:true,declared_scope_complete:true,platform_catalogue_complete:false,source_atomic_snapshot:null,scope_version:m.scope_hash,discovery_pass_id:d.id,measurement_pass_id:m.id,started_at:m.started_at,completed_at:m.completed_at,field_span_seconds:span/1000,max_capture_span_seconds:1200,rank_scope:'本轮 ENGLISH/POPULAR 公开查询精确集合；来源未提供原子快照版本或平台全集承诺'};
  const observation={platform:'goodshort',min_reader:10,at_ms:clock(),coverage,row_times:Object.fromEntries(allRows.map(row=>[row.id,row.source_read_at])),read_traces:Object.fromEntries(allRows.map(row=>[row.id,row.source_read_trace]))};
  await validateGoodshortApiDiscovery(observation,archive,m.ids,archive.hash,m.scope_hash,allRows);
  await io.heartbeat();inSave=true;await save([{key:'own:discovery-pass:goodshort:'+d.id,value:archive,ignore:true}]);inSave=false;
  return {platform:'goodshort',language:'en',source_kind:'official_public_api',source_url:GOODSHORT_API.url,rows:allRows,metric:{field:'viewCount',label:'官网 API 原始计数字段',precision:'public_integer',growth_supported:true,ranking_mode:'counter',semantic_version:SEMANTIC,meaning:'官方公开 ENGLISH/POPULAR 查询原始整数；与展示约值、旧详情计数路径独立，仅按真实有效时点比较观测变化。'},coverage};
 }catch(error){
  if(error.quality_reference_invalid)pass.invalidated=true;
  if(!error.durable_checkpoint&&!inSave){pass.last_error=error.name==='AbortError'?'官网 API 读取超时':String(error.message).slice(0,200);if(error.budget_until)pass.budget_until=error.budget_until;try{await save();}catch(saveError){saveError.original_error=String(error.message);throw saveError;}}
  throw error;
 }
}

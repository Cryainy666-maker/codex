// Pure business schema. No network, database, Node imports, or hidden clock reads.
import {text,safeInteger} from './public-page-data.mjs';

export const CHANNEL='goodshort-genres-search-v1';
export const SEMANTIC='goodshort.viewCount.genres-search-public-v1';
export const GOODSHORT_API=Object.freeze({url:'https://www.goodshort.com/hwycreels/genres/search',method:'POST',platform:'goodshort',pageSize:12,language:'ENGLISH',version:10,min_reader:10,stage_encoding:'api-pages-v10',max_span_seconds:1200,max_records:20000});
const QUERY=Object.freeze({tagList:[],pageSize:12,recommendBook:1,recommendHotSearch:1,recommendTag:1,popular:'POPULAR',language:'ENGLISH'});
const HASH=/^[a-f0-9]{64}$/,TOKEN=/^[A-Za-z0-9_-]{1,100}$/;
const fail=message=>{throw new Error('GoodShort API：'+message);};
const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const time=value=>typeof value==='string'&&Number.isFinite(Date.parse(value))?Date.parse(value):NaN;
const own=(value,key)=>Object.prototype.hasOwnProperty.call(value,key);
export const goodshortHash=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(value))))).map(v=>v.toString(16).padStart(2,'0')).join('');
export function goodshortPayload(page){if(!Number.isSafeInteger(page)||page<1||page>20000)fail('请求页号无效');return {tagList:[],pageNo:page,pageSize:12,recommendBook:1,recommendHotSearch:1,recommendTag:1,popular:'POPULAR',language:'ENGLISH'};}
export const goodshortQueryHash=()=>goodshortHash(QUERY);
export function apiPageKey(measurementId,page){if(typeof measurementId!=='string'||!TOKEN.test(measurementId))fail('measurement ID 无效');goodshortPayload(page);return 'own:catalog-pass-batch:goodshort:'+measurementId+':'+String(page).padStart(5,'0');}
const omitHash=value=>{const {hash,...core}=value;return core;};
function hashCheck(actual,value,hashJSON,label){if(typeof hashJSON!=='function')fail('缺少同步 hashJSON');if(!HASH.test(actual||'')||actual!==hashJSON(value))fail(label+'哈希不一致');}
function payloadCheck(payload,page){if(!object(payload)||!equal(payload,goodshortPayload(page)))fail('请求 payload 不符合已观察客户端固定查询');}
function traceCheck(trace,page,hashJSON){
 if(!object(trace)||trace.source_url!==GOODSHORT_API.url||trace.request_method!=='POST'||trace.statistics_updated_at!==null||!HASH.test(trace.response_sha256||'')||safeInteger(trace.bytes)===null||trace.bytes===0||trace.bytes>5*1024*1024||!(trace.http_date===null||typeof trace.http_date==='string'))fail('HTTP 读取证据字段缺失或来源不符');
 const start=time(trace.request_started_at),headers=time(trace.response_headers_received_at),end=time(trace.response_completed_at);
 if(!Number.isFinite(start)||!Number.isFinite(headers)||!Number.isFinite(end)||start>headers||headers>end)fail('HTTP 三读取时钟无效');
 payloadCheck(trace.request_payload,page);hashCheck(trace.request_body_sha256,trace.request_payload,hashJSON,'请求正文');hashCheck(trace.query_hash,QUERY,hashJSON,'固定查询');return end;
}
function pageMeta(json,page){
 if(!object(json)||json.status!==0||json.success!==true||!object(json.data?.books))fail('主 books section 或成功状态改变');
 const b=json.data.books,total=safeInteger(b.total),pages=safeInteger(b.pages);
 if(b.current!==page||b.size!==12||total===null||total<1||total>GOODSHORT_API.max_records||pages!==Math.ceil(total/12)||page>pages||!Array.isArray(b.records))fail('分页身份、size、total 或 pages 无效');
 const count=page===pages?total-12*(pages-1):12;if(b.records.length!==count)fail('主 records 页长度与精确末页余数不符');return {page_no:page,current:page,size:12,reported_total:total,reported_pages:pages};
}
function candidateURL(raw,work_id){
 const slug=raw.bookResourceUrl;if(typeof slug!=='string'||slug.length>1000||!slug.endsWith('-'+work_id)||!/^[\p{L}\p{N}_~-]+$/u.test(slug)||slug.startsWith('-'))fail('官方客户端作品路由 slug 无效');
 return 'https://www.goodshort.com/drama/'+slug;
}
function anchorCheck(anchor){if(!object(anchor)||typeof anchor.observation_id!=='string'||!anchor.observation_id||typeof anchor.snapshot_id!=='string'||!anchor.snapshot_id||!Number.isFinite(time(anchor.read_at)))fail('质量阈值 anchor 无效');}
export function validateGoodshortComparisonRefs(refs){
 if(!object(refs)||refs.version!==1||refs.channel!==CHANNEL||refs.semantic_version!==SEMANTIC||refs.field!=='viewCount'||refs.precision!=='public_integer'||!object(refs.by_id)||Object.keys(refs.by_id).length>20000)fail('质量阈值格式无效');
 if(refs.anchor!==null)anchorCheck(refs.anchor);
 for(const [id,ref] of Object.entries(refs.by_id)){if(!/^goodshort:en:\d{5,24}$/.test(id)||!object(ref)||ref.work_id!==id.slice(13)||ref.language!=='en'||safeInteger(ref.value)===null)fail('质量阈值身份或数值无效');anchorCheck(ref.anchor);}
 return true;
}
export function buildGoodshortComparisonRefs(previous){
 const refs={version:1,channel:CHANNEL,semantic_version:SEMANTIC,field:'viewCount',precision:'public_integer',anchor:null,by_id:{}};
 if(previous===null||previous===undefined)return refs;
 if(!object(previous)||!Array.isArray(previous.rows))fail('前一正式质量参考读取结果无效');
 const shared={observation_id:previous.observation_id,snapshot_id:previous.snapshot_id,read_at:previous.read_at};anchorCheck(shared);refs.anchor=shared;
 const seen=new Set();for(const row of previous.rows){
  if(row?.platform!=='goodshort'||row.language!=='en'||row.id!=='goodshort:en:'+row.work_id||row.counter?.field!=='viewCount'||row.counter.semantic_version!==SEMANTIC||row.counter.precision!=='public_integer')continue;
  if(seen.has(row.id))fail('前一正式质量参考重复身份');seen.add(row.id);
  const counter=row.counter;let value=counter.value,anchor={...shared,read_at:previous.row_times?.[row.id]||row.source_read_at||shared.read_at};
  if(counter.comparison_eligible===false){value=counter.comparison_reference_value;anchor=counter.comparison_reference;}
  if(safeInteger(value)===null)fail('前一正式质量参考缺少有效阈值');anchorCheck(anchor);
  refs.by_id[row.id]={work_id:row.work_id,language:row.language,value,anchor:structuredClone(anchor)};
 }
 validateGoodshortComparisonRefs(refs);return refs;
}
export function goodshortPageComparisonRefs(refs,ids){
 validateGoodshortComparisonRefs(refs);
 if(!Array.isArray(ids)||ids.length>12||new Set(ids).size!==ids.length||ids.some(id=>!/^goodshort:en:\d{5,24}$/.test(id)))fail('页质量阈值身份范围无效');
 const by_id={};for(const id of ids)if(own(refs.by_id,id))by_id[id]=structuredClone(refs.by_id[id]);
 return {version:refs.version,channel:refs.channel,semantic_version:refs.semantic_version,field:refs.field,precision:refs.precision,anchor:structuredClone(refs.anchor),by_id};
}
export function goodshortApiRow(raw,ordinal,page,trace,comparisonRefs=null){
 if(!object(raw)||typeof raw.bookId!=='string'||!/^\d{5,24}$/.test(raw.bookId)||raw.language!=='ENGLISH'||typeof raw.bookName!=='string'||!text(raw.bookName)||safeInteger(raw.viewCount)===null)fail('作品 ID、原名、实际语种或安全整数计数无效');
 const work_id=raw.bookId,id='goodshort:en:'+work_id,original_title=text(raw.bookName),candidate_url=candidateURL(raw,work_id),value=raw.viewCount;
 const ref=comparisonRefs?.by_id?.[id],counter={field:'viewCount',value,raw_display:text(raw.viewCountDisplay),precision:'public_integer',growth_supported:true,semantic_version:SEMANTIC,scope:CHANNEL,comparison_eligible:true};
 if(ref){if(time(ref.anchor.read_at)>time(trace.response_completed_at))fail('质量阈值来自当前读取之后');counter.comparison_reference_value=ref.value;counter.comparison_reference=structuredClone(ref.anchor);if(value<ref.value){counter.comparison_eligible=false;counter.comparison_reason='same_channel_counter_regression_pending_review';}}
 const tags=(Array.isArray(raw.tagsList)?raw.tagsList:[]).map(tag=>text(typeof tag==='string'?tag:tag?.name)).filter(Boolean).slice(0,8);
 return {id,platform:'goodshort',work_id,language:'en',original_title,episodes:safeInteger(raw.chapterCount),tags,content_kind:'series',rank_eligible:true,source_url:GOODSHORT_API.url,candidate_url,candidate_method:'official_client_book_resource_route_pending',source_read_at:trace.response_completed_at,source_read_trace:structuredClone(trace),counter,collection:{field:'followCount',value:safeInteger(raw.followCount),precision:safeInteger(raw.followCount)===null?'unknown':'public_integer'},source_fields:{viewCount:value,followCount:safeInteger(raw.followCount),viewCountDisplay:text(raw.viewCountDisplay),original_language:raw.language,primary_path:`data.books.records[${ordinal}].viewCount`,row_json_path:`data.books.records[${ordinal}]`,ordinal,pageNo:page,query_hash:trace.query_hash,request_body_sha256:trace.request_body_sha256,raw_record:structuredClone(raw),work_candidate_url:candidate_url,query_scope:'ENGLISH:POPULAR',note:'官方目录 API 原始字段；展示约值单独保留，不假设换算关系'},synopsis:text(raw.introduction).slice(0,2200),synopsis_source:'official_catalogue_introduction',discovery_source_url:GOODSHORT_API.url};
}
export async function parseGoodshortApiPage(record,page){
 goodshortPayload(page);const meta=pageMeta(record?.json,page),query_hash=await goodshortQueryHash(),request_body_sha256=await goodshortHash(goodshortPayload(page));
 traceCheck(record.trace,page,v=>equal(v,QUERY)?query_hash:equal(v,goodshortPayload(page))?request_body_sha256:fail('解析哈希输入不符'));
 const raw_records=structuredClone(record.json.data.books.records),rows=raw_records.map((raw,i)=>goodshortApiRow(raw,i,page,record.trace));
 if(new Set(rows.map(row=>row.id)).size!==rows.length)fail('本页重复身份');return {meta,rows,raw_records,trace:structuredClone(record.trace),payload:goodshortPayload(page),query_hash,request_body_sha256};
}
function rowCheck(row,expected){
 if(!object(row))fail('行内容缺失');for(const key of Object.keys(expected))if(!equal(row[key],expected[key]))fail('行原文、计数、身份、路径、质量阈值或 trace 不一致：'+key);
 if(own(row,'episode_metadata'))fail('API 行不得伪造首集详情 metadata');
}
export function validateGoodshortApiGroupCore(value,pass=null,{hashJSON}={}){
 if(!object(value)||value.version!==10||value.platform!=='goodshort'||value.channel!==CHANNEL||!TOKEN.test(value.pass_id||'')||!TOKEN.test(value.discovery_id||''))fail('页组版本或身份无效');
 const p=value.page_no;goodshortPayload(p);const meta=pageMeta({status:0,success:true,data:{books:{current:value.current,size:value.size,total:value.reported_total,pages:value.reported_pages,records:value.raw_records}}},p);
 payloadCheck(value.payload,p);traceCheck(value.trace,p,hashJSON);hashCheck(value.query_hash,QUERY,hashJSON,'页组固定查询');hashCheck(value.request_body_sha256,value.payload,hashJSON,'页组请求');
 if(!equal(value.trace.request_payload,value.payload)||value.trace.request_body_sha256!==value.request_body_sha256||value.trace.query_hash!==value.query_hash)fail('页组请求与 trace 不符');
 if(!Array.isArray(value.ids)||!Array.isArray(value.rows)||value.rows.length!==value.raw_records.length||value.ids.length!==value.rows.length||new Set(value.ids).size!==value.ids.length)fail('页组行数或身份重复');
 const fullRefs=pass?.measurement?.comparison_refs,refs=value.comparison_refs??null;
 if(refs){validateGoodshortComparisonRefs(refs);if(Object.keys(refs.by_id).length>12||Object.keys(refs.by_id).some(id=>!value.ids.includes(id)))fail('页质量阈值含页外身份');}
 if(fullRefs){const expectedRefs=goodshortPageComparisonRefs(fullRefs,value.ids);if(refs?!equal(refs,expectedRefs):Object.keys(expectedRefs.by_id).length!==0)fail('页质量阈值子集与 pass 完整参考不符');}
 for(let i=0;i<value.rows.length;i++){const entry=value.rows[i],expected=goodshortApiRow(value.raw_records[i],i,p,value.trace,refs);if(!object(entry)||entry.ordinal!==i||entry.id!==expected.id||value.ids[i]!==expected.id)fail('页组行序或原始 records 身份不符');rowCheck(entry.row,expected);hashCheck(entry.hash,entry.row,hashJSON,'行');}
 hashCheck(value.scope_hash,value.ids.slice().sort(),hashJSON,'页身份范围');hashCheck(value.hash,omitHash(value),hashJSON,'页组');
 if(pass){const m=pass.measurement;if(pass.version!==10||pass.channel!==CHANNEL||pass.platform!=='goodshort'||!object(m)||m.id!==value.pass_id||pass.discovery?.id!==value.discovery_id||m.stage_encoding!=='api-pages-v10'||m.query_hash!==value.query_hash||pass.query_hash!==value.query_hash||pass.discovery.reported_total!==null&&pass.discovery.reported_total!==meta.reported_total||pass.discovery.reported_pages!==null&&pass.discovery.reported_pages!==meta.reported_pages)fail('页组与 pass 的测量代际或查询不符');
  if(m.page_cursor!==undefined){const description=pass.discovery.pages?.[String(p)];if(!Number.isSafeInteger(m.page_cursor)||p>m.page_cursor||!Array.isArray(m.ids)||value.ids.some(id=>!m.ids.includes(id))||!description||description.group_hash!==value.hash||description.page_key!==apiPageKey(m.id,p))fail('页组未被 pass 精确游标承诺');}
 }
 return true;
}
function archiveGroups(value){return object(value?.discovery?.pages)?Object.values(value.discovery.pages):[];}
// Return exact JSON strings to hash; caller may implement sync SHA using its host API.
export function collectGoodshortApiHashInputs(...values){
 const inputs=new Map(),add=value=>{if(value!==undefined){const json=JSON.stringify(value);if(json!==undefined)inputs.set(json,value);}};add(QUERY);
 function group(g){if(!object(g))return;add(g.payload);add(g.trace?.request_payload);add(Array.isArray(g.ids)?g.ids.slice().sort():null);for(const entry of g.rows||[])add(entry?.row);add(omitHash(g));}
 for(const value of values){if(Array.isArray(value)){add(value);continue;}if(!object(value))continue;if(value.page_no!==undefined)group(value);for(const g of archiveGroups(value))group(g);if(value.discovery&&value.min_reader!==undefined)add(omitHash(value));if(value.measurement?.ids)add(value.measurement.ids);}
 return [...inputs.keys()];
}
async function asyncHashOptions(...values){const cache=new Map(),inputs=collectGoodshortApiHashInputs(...values);for(let i=0;i<inputs.length;i+=32)await Promise.all(inputs.slice(i,i+32).map(async json=>cache.set(json,Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(json)))).map(v=>v.toString(16).padStart(2,'0')).join(''))));return {hashJSON:value=>cache.get(JSON.stringify(value))||fail('异步校验缺少哈希输入')};}
export async function validateGoodshortApiGroup(value,pass=null){return validateGoodshortApiGroupCore(value,pass,await asyncHashOptions(value,pass));}
export function validateGoodshortApiDiscoveryCore(observation,archive,ids,archiveHash,scopeHash,rows,{hashJSON}={}){
 const c=observation?.coverage,d=archive?.discovery;
 if(observation?.platform!=='goodshort'||observation.min_reader!==10)fail('正式观测来源或最小 reader 版本不符');
 if(!object(archive)||archive.version!==10||archive.min_reader!==10||archive.platform!=='goodshort'||archive.channel!==CHANNEL||!TOKEN.test(archive.id||'')||!TOKEN.test(archive.measurement_id||'')||archive.id!==d?.id||!object(d)||!object(d.pages)||d.complete!==true||d.source_movement!==false||d.selector!=='ENGLISH:POPULAR'||d.next_page!==null)fail('正式归档版本、渠道或完成状态无效');
 hashCheck(archive.hash,omitHash(archive),hashJSON,'正式归档');if(archive.hash!==archiveHash)fail('外层归档哈希不符');hashCheck(archive.query_hash,QUERY,hashJSON,'归档固定查询');
 if(!Array.isArray(ids)||!equal(ids,ids.slice().sort())||new Set(ids).size!==ids.length||!Array.isArray(rows)||rows.length!==ids.length||new Set(rows.map(r=>r.id)).size!==rows.length)fail('正式身份集合或 snapshot 重复/缺失');hashCheck(scopeHash,ids,hashJSON,'正式范围');
 validateGoodshortComparisonRefs(archive.comparison_refs);
 const total=safeInteger(d.reported_total),pages=safeInteger(d.reported_pages);if(total===null||total<1||pages!==Math.ceil(total/12)||ids.length!==total||Object.keys(d.pages).length!==pages)fail('正式归档页数或 unique total 不符');
 if(!object(observation.row_times)||!object(observation.read_traces)||!equal(Object.keys(observation.row_times).sort(),ids)||!equal(Object.keys(observation.read_traces).sort(),ids))fail('正式观测时钟身份集合不符');
 const union=[],byId=new Map(rows.map(row=>[row.id,row])),times=[],starts=[];
 for(let page=1;page<=pages;page++){
  if(!own(d.pages,String(page)))fail('正式归档缺页');const group=d.pages[String(page)];
  validateGoodshortApiGroupCore(group,{version:10,platform:'goodshort',channel:CHANNEL,query_hash:archive.query_hash,discovery:d,measurement:{id:archive.measurement_id,stage_encoding:'api-pages-v10',query_hash:archive.query_hash,comparison_refs:archive.comparison_refs}},{hashJSON});
  if(group.page_no!==page||group.reported_total!==total||group.reported_pages!==pages||group.query_hash!==archive.query_hash)fail('归档页位置或范围改变');
  starts.push(time(group.trace.request_started_at));times.push(time(group.trace.response_completed_at));
  for(const entry of group.rows){union.push(entry.id);const saved=byId.get(entry.id);if(!saved)fail('正式 snapshot 缺原始页作品');const expected=entry.row;
   // Snapshot storage strips clocks; observation restores those separately.
   for(const key of Object.keys(expected)){if(key==='source_read_at'||key==='source_read_trace')continue;if(!equal(saved[key],expected[key]))fail('正式 snapshot 与 API 原始页不符：'+key);}
   if(saved.source_read_at!==undefined&&saved.source_read_at!==group.trace.response_completed_at||saved.source_read_trace!==undefined&&!equal(saved.source_read_trace,group.trace))fail('正式行读取证据与归档不符');
   if(observation.row_times?.[entry.id]!==group.trace.response_completed_at||!equal(observation.read_traces?.[entry.id],group.trace))fail('正式观测 row clock 或请求 trace 与归档不符');
  }
 }
 if(new Set(union).size!==total||!equal(union.slice().sort(),ids)||!equal(d.seen_ids,ids))fail('归档各页并集与最终精确范围不符');
 const min=Math.min(...times),max=Math.max(...times),first=Math.min(...starts),started=time(d.started_at),completed=time(d.completed_at),at=observation.at_ms;
 if(!Number.isFinite(started)||!Number.isFinite(completed)||started>first||completed<max||max-min>1200000||max-started>1200000||!Number.isSafeInteger(at)||at<max||completed>at)fail('实际采集跨度或完成/观测时钟无效');
 if(!object(c)||c.kind!=='durable_public_directory'||c.channel!==CHANNEL||c.version!==10||c.query_hash!==archive.query_hash||c.query_scope!=='ENGLISH:POPULAR'||c.discovery_pass_id!==archive.id||c.measurement_pass_id!==archive.measurement_id||c.scope_version!==scopeHash||c.read_complete!==true||c.declared_scope_complete!==true||c.public_directory_complete!==true||c.platform_catalogue_complete!==false||c.source_movement!==false||c.candidate_count!==total||c.declared_scope_count!==total||c.measured_count!==total||c.pages_read!==pages||c.total_pages!==pages||c.total_declared!==total||c.started_at!==d.started_at||c.completed_at!==d.completed_at||c.field_span_seconds!==(max-min)/1000||c.max_capture_span_seconds!==1200)fail('正式 coverage 与原始查询归档不一致');
 return true;
}
export async function validateGoodshortApiDiscovery(observation,archive,ids,archiveHash,scopeHash,rows){return validateGoodshortApiDiscoveryCore(observation,archive,ids,archiveHash,scopeHash,rows,await asyncHashOptions(archive,ids));}

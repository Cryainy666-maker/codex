// Independent public-series contract. Sync core is shared by GET and offline backup.
import {parseOriginalsCore,parseShowCore,parseWatchCore,ORIGINALS_URL} from './sceneweaver-parser.mjs';
import {flightData,findObjects} from './public-page-data.mjs';
export const SCENE_CONTRACT='sceneweaver-originals-series-sum-v1';
export const SCENE_KIND='official_originals_series_v11';
export const SCENE_READING='official-series-record-v11';
export const SCENE_SEMANTIC='sceneweaver.publication.viewCount.series-sum-v1';
export const SCENE_SPAN_MS=5*60000;
const HASH=/^[a-f0-9]{64}$/,UUID=/^[a-f0-9-]{36}$/;
const fail=message=>{throw new Error('SceneWeaver闭包：'+message);};
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b),clone=structuredClone;
const input=value=>typeof value==='string'?value:JSON.stringify(value);
export function sceneReferenceIdentity(meta){
 if(!meta)return null;if(meta.platform!=='sceneweaver')fail('当前状态来源不符');
 const s=meta.current_snapshot_id,o=meta.current_observation_id;
 if(s===undefined&&o===undefined)return null;
 if(typeof s!=='string'||!/^sceneweaver:[a-f0-9]{24}$/.test(s)||typeof o!=='string'||!UUID.test(o))fail('质量参考双指针不完整');
 return {snapshot_id:s,observation_id:o};
}
export function validateSceneReferencePair(identity,observation,snapshot){
 if(!identity||observation?.platform!=='sceneweaver'||observation.id!==identity.observation_id||observation.snapshot_id!==identity.snapshot_id||snapshot?.platform!=='sceneweaver'||snapshot.id!==identity.snapshot_id)fail('当前观测、快照与双指针不一致');
 return true;
}
export const sceneHash=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(input(value))))).map(v=>v.toString(16).padStart(2,'0')).join('');

// Pure parsers never compare provisional hashes. Resolve nested descriptor hashes
// before the validating core runs; no provisional result is accepted or persisted.
export async function withSceneHashes(factory){
 const cache=new Map();
 for(let round=0;round<12;round++){
  const missing=new Set(),hashValue=text=>{if(typeof text!=='string')fail('哈希输入不是原文');if(cache.has(text))return cache.get(text);missing.add(text);return '0'.repeat(64);};
  const value=factory(hashValue);
  if(!missing.size)return {value,hashValue};
  await Promise.all([...missing].map(async text=>cache.set(text,await sceneHash(text))));
 }
 fail('媒体描述符哈希依赖过深');
}
export async function parseSceneOriginals(html){return (await withSceneHashes(hashValue=>parseOriginalsCore(html,{hashValue}))).value;}
export async function parseSceneShow(html,expected){return (await withSceneHashes(hashValue=>parseShowCore(html,expected,{hashValue}))).value;}
export async function parseSceneWatch(html,expected){return (await withSceneHashes(hashValue=>parseWatchCore(html,expected,{hashValue}))).value;}
const showSignature=show=>({show_id:show.show_id,show_url:show.show_url,show_title:show.show_title,episodes:show.episodes,synopsis:show.synopsis,production_statement:show.production_statement});
const catalogueSignature=catalogue=>catalogue.shows.map(({show_id,show_url,show_title})=>({show_id,show_url,show_title}));

// Derivation has no acceptance side effects. Every counter is recovered from the
// exact WatchClient pub slot, with its own canonical series context.
export function deriveSceneArchiveCore(archive,{hashValue}={}){
 if(!archive||archive.version!==11||archive.contract!==SCENE_CONTRACT||archive.platform!=='sceneweaver'||!UUID.test(archive.id||'')||!Array.isArray(archive.shows))fail('来源/格式/采集ID无效');
 const catalogue=parseOriginalsCore(archive.catalogue_open?.html,{hashValue}),closing=parseOriginalsCore(archive.catalogue_close?.html,{hashValue});
 if(!eq(catalogueSignature(catalogue),catalogueSignature(closing))||archive.shows.length!==catalogue.declared_count)fail('开始/结束目录声明范围不一致');
 const rows=[],readings={},entries=[],documents=[archive.catalogue_open],seen=new Set();
 for(let index=0;index<catalogue.shows.length;index++){
  const candidate=catalogue.shows[index],saved=archive.shows[index];
  if(!saved||saved.show_id!==candidate.show_id||seen.has(saved.show_id)||!Array.isArray(saved.episodes))fail('作品集合有缺失、重复或错序');seen.add(saved.show_id);
  const show=parseShowCore(saved.open?.html,candidate,{hashValue}),end=parseShowCore(saved.close?.html,candidate,{hashValue});
  if(!eq(showSignature(show),showSignature(end))||saved.episodes.length!==show.episodes.length)fail('剧集成员、版本声明或作品内容在采集中改变');
  const publications=saved.episodes.map((record,i)=>{
   const member=show.episodes[i];if(record.publication_id!==member.publication_id)fail('逐集原文不完整或错序');
   return parseWatchCore(record.document?.html,{show,watch_url:member.watch_url,episode_number:member.episode_number},{hashValue});
  });
  const scope=publications.map(pub=>({publication_id:pub.publication_id,episode_number:pub.episode_number,media_version:pub.media_version}));
  const comparison_scope_hash=hashValue(JSON.stringify(scope)),first=publications[0],id='sceneweaver:und:'+show.show_id;
  const value=publications.reduce((sum,pub)=>sum+pub.counter.value,0);if(!Number.isSafeInteger(value)||value<0)fail('逐集整数合计溢出');
  const components=publications.map((pub,i)=>({publication_id:pub.publication_id,episode_number:pub.episode_number,value:pub.counter.value,field:'viewCount',media_version:pub.media_version,trace:clone(saved.episodes[i].document.trace)}));
  const completed=components.map(c=>Date.parse(c.trace?.response_completed_at)),source_read_at=components[completed.indexOf(Math.max(...completed))]?.trace.response_completed_at;
  const row={id,platform:'sceneweaver',work_id:show.show_id,language:'und',original_title:show.show_title,episodes:show.episodes.length,tags:[],content_kind:'series',rank_eligible:true,
   counter:{field:'sum(publication.viewCount)',value,precision:'public_integer',semantic_version:SCENE_SEMANTIC,comparison_scope_hash,scope:'exact_declared_episode_set_sum'},
   collection:{field:'not_published',value:null,precision:'unknown',growth_supported:false},
   source_url:show.show_url,candidate_url:first.watch_url,candidate_method:'official_show_and_all_episode_contexts',synopsis:show.synopsis,evidence_scope:'official_show_synopsis',source_read_at,
   native_positions:[{section:'官方Originals完整声明集合',position:index+1}],
   source_fields:{primary_path:'WatchClient.props.pub.viewCount; all members of exact show manifest',audio_language:'unknown',language_basis:first.language_basis,declared_durations:show.episodes.map(e=>({publication_id:e.publication_id,seconds:e.declared_duration_seconds})),actual_media_durations:null,
    episode_counters:publications.map(pub=>({publication_id:pub.publication_id,episode_number:pub.episode_number,value:pub.counter.value,media_version:pub.media_version,publication_title:pub.publication_title,owner_name:pub.owner_name})),
    first_publication_id:first.publication_id,first_media_version:first.media_version,company_status:'unverified',production_statement:show.production_statement,
    classification_subject:{media_version:first.media_version,entry_url:first.watch_url,edition:'public_release_unspecified'},
    note:'本次明确成员集的单集公开计数之和；不是官网单一整剧指标，不是独立观众。媒体hash是公开描述符，不是视频内容hash。'}};
  rows.push(row);readings[id]=components;
  entries.push({row,entry:{work_id:show.show_id,platform:'sceneweaver',language:'und',original_title:show.show_title,url:first.watch_url,status:'verified',kind:'platform_episode',availability:'platform',verification_version:'official-sceneweaver-entry-v11',evidence_url:first.watch_url,work_evidence_url:show.show_url,evidence_title:first.publication_title,method:'official_show_all_members_and_first_publication_v11',first_publication_id:first.publication_id,media_version:first.media_version,episode_number:1,checked_at:first&&saved.episodes[0].document.trace.response_completed_at,playback_verified:false}});
  documents.push(saved.open,...saved.episodes.map(e=>e.document),saved.close);
 }
 documents.push(archive.catalogue_close);
 const ids=rows.map(r=>r.id).sort(),times=Object.values(readings).flat().map(c=>Date.parse(c.trace?.response_completed_at));
 return {catalogue,rows,readings,entries,documents,ids,scope_hash:hashValue(JSON.stringify(ids)),min_ms:Math.min(...times),max_ms:Math.max(...times)};
}
function traceCheck(record,hashValue){
 const trace=record?.trace,begin=Date.parse(trace?.request_started_at),headers=Date.parse(trace?.response_headers_received_at),end=Date.parse(trace?.response_completed_at),url=trace?.source_url;
 const a=record?.archive;
 const capabilityValues=findObjects(flightData(record.html),v=>Object.hasOwn(v,'captionToken')).map(v=>v.captionToken),marker='$REDACTED_CAPTION_CAPABILITY';
 if(capabilityValues.some(v=>v!==undefined&&v!==null&&v!==''&&v!=='$undefined'&&v!==marker))fail('归档仍含未脱敏字幕能力字段');
 if(capabilityValues.includes(marker)!==(Array.isArray(a?.redaction_fields)&&eq(a.redaction_fields,['captionToken'])))fail('字幕能力字段与脱敏声明不一致');
 if(!trace||typeof record.html!=='string'||!HASH.test(trace.response_sha256||'')||!a||a.format!=='public-html-caption-redacted-v1'||a.original_body_retained!==false||a.original_sha256!==trace.response_sha256||a.original_bytes!==trace.bytes||a.redacted_sha256!==hashValue(record.html)||a.redacted_bytes!==new TextEncoder().encode(record.html).length||!Array.isArray(a.redaction_fields)||a.redaction_fields.some(v=>v!=='captionToken')||!Number.isSafeInteger(a.replacement_count)||a.replacement_count<0||!Number.isSafeInteger(trace.bytes)||trace.bytes<1||trace.bytes>3*1024*1024||trace.statistics_updated_at!==null||!Number.isFinite(begin)||!Number.isFinite(headers)||begin>headers||headers>end||!Number.isFinite(end))fail('HTTP原始hash/脱敏副本、三时钟或大小无效');
 if(!a.redaction_fields.length&&(a.redacted_sha256!==trace.response_sha256||a.redacted_bytes!==trace.bytes||a.replacement_count!==0)||a.redaction_fields.length&&a.replacement_count<1)fail('脱敏声明与原始/副本关系不一致');
 let u;try{u=new URL(url);}catch{fail('HTTP来源URL无效');}
 if(u.origin!=='https://www.sceneweaver.ai'||u.username||u.password||u.search||u.hash||!(/^\/originals(?:\/[a-z0-9-]+--[A-Za-z0-9]{20})?$/.test(u.pathname)||/^\/watch\/[A-Za-z0-9]{20}$/.test(u.pathname)))fail('归档含未核官方路由');
 return {begin,end,url};
}
export function sceneClockFields(derived){return {reading_schema:SCENE_READING,row_times:Object.fromEntries(derived.rows.map(row=>[row.id,row.source_read_at])),read_components:clone(derived.readings),row_time_min_ms:derived.min_ms,row_time_max_ms:derived.max_ms};}
export function validateSceneClocks(observation,refs){
 if(observation.platform!=='sceneweaver'||observation.min_reader!==11||observation.reading_schema!==SCENE_READING||!Number.isSafeInteger(observation.at_ms)||Date.parse(observation.observed_at)!==observation.at_ms)fail('系列观测格式/保存时钟无效');
 const ids=Object.keys(refs).sort();if(!eq(Object.keys(observation.row_times||{}).sort(),ids)||!eq(Object.keys(observation.read_components||{}).sort(),ids))fail('系列读取证据身份集合不一致');
 const times=[];
 for(const id of ids){const components=observation.read_components[id];if(!Array.isArray(components)||!components.length||new Set(components.map(c=>c.publication_id)).size!==components.length)fail('组成剧集读取证据缺失');const ends=[];
  for(const c of components){const t=c.trace,a=Date.parse(t?.request_started_at),b=Date.parse(t?.response_headers_received_at),e=Date.parse(t?.response_completed_at);if(!t||!Number.isFinite(a)||!Number.isFinite(b)||a>b||b>e||!Number.isFinite(e)||e>observation.at_ms||t.source_url!=='https://www.sceneweaver.ai/watch/'+c.publication_id||!HASH.test(t.response_sha256||'')||!Number.isSafeInteger(t.bytes)||t.bytes<1||t.statistics_updated_at!==null||!Number.isSafeInteger(c.value)||c.value<0||c.field!=='viewCount')fail('逐集真实计数或HTTP证据无效');ends.push(e);times.push(e);}
  if(Date.parse(observation.row_times[id])!==Math.max(...ends))fail('系列代表读取时间必须是最后组成字段完成时刻');
 }
 if(!times.length||observation.row_time_min_ms!==Math.min(...times)||observation.row_time_max_ms!==Math.max(...times)||Math.max(...times)-Math.min(...times)>SCENE_SPAN_MS)fail('系列组成字段全范围跨度无效');
 return true;
}
export function sceneCoverage(archive,derived){return {kind:SCENE_KIND,contract:SCENE_CONTRACT,version:11,discovery_pass_id:archive.id,archive_hash:archive.hash,scope_version:derived.scope_hash,label:'官方Originals声明集合 · 已核全部剧集',read_complete:true,declared_scope_complete:true,public_directory_complete:true,platform_catalogue_complete:false,candidate_count:derived.rows.length,declared_scope_count:derived.rows.length,measured_count:derived.rows.length,total_declared:derived.rows.length,pages_read:1,total_pages:1,source_movement:false,field_span_seconds:(derived.max_ms-derived.min_ms)/1000,max_capture_span_seconds:300,rank_scope:'本次官方Originals声明集合；非全站public feed/平台全集',started_at:archive.started_at,completed_at:archive.completed_at};}
export function validateSceneArchiveCore(observation,archive,rows,{hashValue}={}){
 if(typeof hashValue!=='function'||!HASH.test(archive?.hash||''))fail('缺少完整归档或同步hash能力');
 const {hash:stored,...core}=archive;if(hashValue(JSON.stringify(core))!==stored)fail('永久归档hash不一致');
 const d=deriveSceneArchiveCore(archive,{hashValue}),started=Date.parse(archive.started_at),completed=Date.parse(archive.completed_at);
 if(!d.rows.length||d.rows.length>20000||!Number.isFinite(started)||!Number.isFinite(completed)||completed<started||completed-started>SCENE_SPAN_MS||observation.at_ms<completed||!eq(observation.coverage,sceneCoverage(archive,d)))fail('永久归档范围、格式或采集跨度无效');
 const actual=d.documents.map(record=>traceCheck(record,hashValue));for(let i=0;i<actual.length;i++){const r=actual[i];if(r.begin<started||r.end>completed||i&&r.begin<actual[i-1].end)fail('声明的顺序采集时钟或起终范围不一致');}
 if(actual[0].url!==ORIGINALS_URL||actual.at(-1).url!==ORIGINALS_URL)fail('完整目录起终核对缺失');
 for(let i=0;i<archive.shows.length;i++){const saved=archive.shows[i],show=d.catalogue.shows[i];if(saved.open.trace.source_url!==show.show_url||saved.close.trace.source_url!==show.show_url)fail('作品起终原文来源不符');for(const e of saved.episodes)if(e.document.trace.source_url!=='https://www.sceneweaver.ai/watch/'+e.publication_id)fail('逐集原文与请求入口不符');}
 const byId=new Map(rows.map(row=>[row.id,row]));if(byId.size!==d.rows.length||rows.length!==d.rows.length)fail('正式行数与声明范围不一致');
 for(const expected of d.rows){const row=byId.get(expected.id);if(!row)fail('正式作品缺失');for(const [key,value]of Object.entries(expected)){if(key==='source_read_at')continue;if(!eq(row[key],value))fail('正式行与逐集原文不符：'+key);}if(observation.row_times?.[expected.id]!==expected.source_read_at||!eq(observation.read_components?.[expected.id],d.readings[expected.id]))fail('正式组成字段或时钟与归档不一致');}
 validateSceneClocks(observation,Object.fromEntries(d.ids.map(id=>[id,true])));return d;
}
export async function prepareSceneArchive(archive){
 const {value,hashValue}=await withSceneHashes(hashValue=>{const derived=deriveSceneArchiveCore(archive,{hashValue});return {derived,hash:hashValue(JSON.stringify(archive))};});
 return {archive:{...archive,hash:value.hash},derived:value.derived};
}
export async function validateSceneArchive(observation,archive,rows){
 const {hashValue}=await withSceneHashes(hashValue=>{const derived=deriveSceneArchiveCore(archive,{hashValue});const {hash,...core}=archive;hashValue(JSON.stringify(core));for(const document of derived.documents)hashValue(document.html);return derived;});
 return validateSceneArchiveCore(observation,archive,rows,{hashValue});
}

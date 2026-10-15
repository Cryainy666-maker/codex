// Traverse actual public links. The persistent pass is independent of a short writer lease.
import {sourceById} from './source-registry.mjs';
import {readOfficialRecord,extractNextData,identity,titleIdentity} from './source-adapters.mjs';
import {initialState,hrefs,text,safeInteger} from './public-page-data.mjs';
import {officialUrl,languageCode} from './platform-adapters.mjs';
export const DETAIL_SPAN_MS=20*60000;
export const SOURCE_BUDGET={hour:5000,day:90000};
export const durableHash=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(value))))).map(v=>v.toString(16).padStart(2,'0')).join('');
const keyFor=platform=>'own:catalog-pass:'+platform;
const iso=at=>new Date(at).toISOString();
export function directoryPage(platform,value){
 try{const s=sourceById(platform),u=new URL(value,s.url);if(u.protocol!=='https:'||u.username||u.password||u.port||!s.hosts.includes(u.hostname)||u.hash)return null;
  u.hostname=new URL(s.url).hostname;
  if(platform==='goodshort'){if(u.pathname!=='/dramas/playlets'||[...u.searchParams.keys()].some(k=>k!=='page'))return null;const raw=u.searchParams.get('page');if(raw!==null&&!/^[1-9]\d{0,4}$/.test(raw))return null;return {url:u.href,page:raw===null?1:Number(raw)};}
  if(platform==='dramabox'){const m=u.pathname.match(/^\/browse\/0(?:\/([1-9]\d{0,4}))?\/?$/);if(!m||u.search)return null;return {url:u.href,page:m[1]?Number(m[1]):1};}
 }catch{}return null;
}
export function parseDirectory(platform,record){
 const current=directoryPage(platform,record.trace.source_url);if(!current)throw new Error('目录地址不属于已声明来源');
 const data=platform==='goodshort'?initialState(record.html).Browse:extractNextData(record.html).props?.pageProps;
 if(!data||!Array.isArray(data.bookList)||data.bookList.length===0)throw new Error('官网主目录返回空列表，保留成功版和已取得游标');
 const pages=safeInteger(platform==='goodshort'?data.totalPage:data.pages),total=platform==='goodshort'?safeInteger(data.total):null;
 if(!pages||pages>20000||current.page>pages||platform==='dramabox'&&(data.pageNo!==current.page||data.locale!=='en'||data.typeTwoId!==0)||platform==='goodshort'&&!['ALL','POPULAR'].includes(data.popular))throw new Error('官网目录页身份、排序或范围元数据改变');
 const anchors=hrefs(record.html),rows=data.bookList.map(book=>{
  const work_id=String(book.bookId||''),language=languageCode(book.language),original_title=text(book.bookName),candidate_url=anchors.map(h=>officialUrl(platform,h,'work',work_id)).find(Boolean);
  if(!/^\d{5,24}$/.test(work_id)||!language||!original_title||!candidate_url)throw new Error('主目录身份或真实作品href缺失');
  return {id:identity({platform,language,work_id}),platform,work_id,language,original_title,source_language:book.language,candidate_url,discovery_source_url:current.url,discovery_read_at:record.trace.response_completed_at};
 });
 if(new Set(rows.map(r=>r.id)).size!==rows.length)throw new Error('官网主目录含重复身份');
 const observed=anchors.map(h=>directoryPage(platform,new URL(h,current.url).href)).filter(Boolean),next=observed.find(p=>p.page===current.page+1)?.url||null;
 if(current.page<pages&&!next)throw new Error('本页未公开相邻下一页；不拼造分页地址');
 return {rows,page:current.page,pages,total,next,selector:platform==='goodshort'?data.popular:'en:typeTwoId=0',trace:record.trace};
}
export function parseDetail(platform,candidate,record){
 const state=platform==='goodshort'?initialState(record.html).BookInfoModule:extractNextData(record.html).props?.pageProps,book=platform==='goodshort'?state?.book:state?.bookInfo;
 if(String(book?.bookId)!==candidate.work_id||titleIdentity(book?.bookName)!==titleIdentity(candidate.original_title)||languageCode(book?.language)!==candidate.language)throw new Error('逐作品详情ID、原名或语种不符');
 const value=safeInteger(book.viewCount);if(value===null)throw new Error('作品详情未公开安全整数计数');
 const first=platform==='goodshort'?state.firstChapterVo:state.chapterList?.[0];
 const chapter_id=String(first?.id??first?.chapterId??''),firstValid=platform==='goodshort'?String(first?.bookId)===candidate.work_id&&first.prevChapterId===0&&Number(first.chapterName)===1&&first.index===0:first?.index===0&&Number(first.indexStr)===1;
 const actual_href=firstValid&&/^\d+$/.test(chapter_id)?hrefs(record.html).map(h=>officialUrl(platform,h,'episode',candidate.work_id)).find(h=>h&&(platform==='goodshort'?new URL(h).pathname.endsWith('/'+first.chapterName+'-'+chapter_id):h.includes('/'+chapter_id+'_'))):null;
 const tags=(Array.isArray(book.tagsList)?book.tagsList.map(t=>text(t.name)):Array.isArray(book.labelList)?book.labelList.map(t=>text(t.labelName)):[]).filter(Boolean).slice(0,8);
 return {id:candidate.id,platform,work_id:candidate.work_id,language:candidate.language,original_title:text(book.bookName),episodes:safeInteger(book.chapterCount),tags,content_kind:'series',rank_eligible:true,
  source_url:record.trace.source_url,candidate_url:candidate.candidate_url,candidate_method:'official_href',source_read_at:record.trace.response_completed_at,source_read_trace:record.trace,
  counter:{field:'viewCount',value,raw_display:text(book.viewCountDisplay),precision:'public_integer',growth_supported:true,semantic_version:platform+'.viewCount.work-detail-public-v1',scope:'official_work_detail_public_field'},
  collection:{field:'followCount',value:safeInteger(book.followCount),precision:safeInteger(book.followCount)===null?'unknown':'public_integer'},
  source_fields:{viewCount:value,followCount:safeInteger(book.followCount),viewCountDisplay:text(book.viewCountDisplay),original_language:book.language,primary_path:platform==='goodshort'?'BookInfoModule.book.viewCount':'pageProps.bookInfo.viewCount',note:'官网原始字段；与缩写展示量分开，不假设换算关系'},
  synopsis:text(book.introduction).slice(0,2200),discovery_source_url:candidate.discovery_source_url,
  episode_metadata:actual_href?{actual_href,chapter_id,episode_number:1,work_id:candidate.work_id,language:candidate.language,verification:'official_work_document_first_chapter_metadata',playback_verified:false}:null};
}
export function validatePassRow(value,pass,id){
 if(!value||value.version!==8||value.pass_id!==pass.measurement.id||value.row?.id!==id||identity(value.row)!==id||value.row.platform!==pass.platform||value.row.counter.semantic_version!==pass.platform+'.viewCount.work-detail-public-v1'||value.row.counter.precision!=='public_integer'||safeInteger(value.row.counter.value)===null||!Number.isFinite(Date.parse(value.row.source_read_at))||value.row.source_read_at!==value.row.source_read_trace?.response_completed_at)throw new Error('持久采集行引用或字段身份无效');
 return value.row;
}
export const STAGE_GROUP_SIZE=64;
export function stageGroupKey(platform,measurement,index){return 'own:catalog-pass-batch:'+platform+':'+measurement.id+':'+String(Math.floor(index/STAGE_GROUP_SIZE)).padStart(5,'0');}
export async function validateStageGroup(value,pass,groupIndex){
 const m=pass.measurement,core=value?{version:value.version,platform:value.platform,pass_id:value.pass_id,scope_hash:value.scope_hash,group_index:value.group_index,group_size:value.group_size,rows:value.rows}:null;
 if(!core||value.version!==9||value.platform!==pass.platform||value.pass_id!==m.id||value.scope_hash!==m.scope_hash||value.group_index!==groupIndex||value.group_size!==STAGE_GROUP_SIZE||!value.rows||Array.isArray(value.rows)||value.hash!==await durableHash(core))throw new Error('持久采集分组身份、范围或哈希无效');
 const allowed=new Set(m.ids.slice(groupIndex*STAGE_GROUP_SIZE,(groupIndex+1)*STAGE_GROUP_SIZE));
 for(const [id,row] of Object.entries(value.rows)){if(!allowed.has(id))throw new Error('持久采集分组含范围外身份');validatePassRow(row,pass,id);if(row.hash!==await durableHash(row.row))throw new Error('持久采集分组行哈希无效');}
 return value;
}
export async function reserveSourceRequest(store,job,at,limits=SOURCE_BUDGET,reserveCount=1){
 if(!Number.isSafeInteger(reserveCount)||reserveCount<1||reserveCount>8)throw new Error('来源请求预留数量无效');
 const key='own:source-budget:'+job.platform,previous=await store.get(key),hour=Math.floor(at/3600000),day=Math.floor((at+8*3600000)/86400000),h=previous?.hour===hour?previous.hour_count:0,d=previous?.day===day?previous.day_count:0;
 let blockedUntil=previous?.blocked_until;
 if(previous?.restriction_schema!==1){const meta=await store.get('own:meta:'+job.platform),status=Number(meta?.last_error?.match(/HTTP (403|429)/)?.[1]),time=Date.parse(meta?.last_attempt_at);if(status&&Number.isFinite(time))blockedUntil=iso(time+(status===403?30:15)*60000);}
 if(blockedUntil&&Date.parse(blockedUntil)>at){const value={...previous,version:8,platform:job.platform,restriction_schema:1,blocked_until:blockedUntil,updated_at:iso(at)};await store.statement(key,value,false,job,at).run();const e=new Error('官网暂时拒绝或限制读取，采集已停止并保存进度');e.budget_until=blockedUntil;e.wait_reason='source_restricted';throw e;}
 if(h>=limits.hour||d>=limits.day){const e=new Error('公开来源请求预算已用尽；保留进度，等待下一时段');e.budget_until=iso(h>=limits.hour?(hour+1)*3600000:(day+1)*86400000-8*3600000);throw e;}
 const granted=Math.min(reserveCount,limits.hour-h,limits.day-d),value={version:8,platform:job.platform,hour,day,hour_count:h+granted,day_count:d+granted,hour_limit:limits.hour,day_limit:limits.day,accounting:'conservative_reserved_upper_bound',restriction_schema:1,blocked_until:null,updated_at:iso(at)},result=await store.statement(key,value,false,job,at).run();
 if(result.meta?.changes===0)throw new Error('来源请求写入权失效，未启动网络读取');return {...value,granted};
}
export async function restrictSource(store,job,error,at){
 if(![403,429].includes(error.http_status))return;
 const key='own:source-budget:'+job.platform,previous=await store.get(key)||{},number=Number(error.retry_after),date=Date.parse(error.retry_after),requested=error.retry_after!==null&&Number.isFinite(number)?at+Math.max(0,number)*1000:Number.isFinite(date)?date:at;
 const validRequested=Number.isFinite(requested)&&Math.abs(requested)<=8640000000000000?requested:at;
 const previousUntil=Date.parse(previous.blocked_until),until=Math.max(at+(error.http_status===403?30:15)*60000,validRequested,Number.isFinite(previousUntil)?previousUntil:at);
 await store.statement(key,{...previous,version:8,restriction_schema:1,platform:job.platform,blocked_until:iso(until),blocked_http_status:error.http_status,updated_at:iso(at)},false,job,at).run();
}
export function passSummary(pass){if(!pass)return null;const discovery=pass.discovery,measurement=pass.measurement,api=pass.version===10&&pass.channel==='goodshort-genres-search-v1';return {pass_id:pass.id,platform:pass.platform,channel:pass.channel||null,stage:api?'public_api':discovery.complete?'measuring':'discovery',pages_read:Object.keys(discovery.pages).length,total_pages:discovery.reported_pages,source_reported_total:discovery.reported_total,discovered_registry_count:Object.keys(pass.registry).length,current_scope_count:discovery.seen_ids.length,measured_count:measurement?.cursor||0,measure_target:api?discovery.reported_total||0:measurement?.ids.length||0,discovery_complete:discovery.complete,source_movement:discovery.source_movement,next_url:discovery.next_url||null,next_page:api?measurement?.next_page:null,started_at:pass.started_at,measurement_started_at:measurement?.started_at||null,last_error:pass.last_error||null,budget_until:pass.budget_until||null};}
function newDiscovery(platform,at){return {id:crypto.randomUUID(),started_at:iso(at),next_url:sourceById(platform).url,pages:{},seen_ids:[],complete:false,reported_pages:null,reported_total:null,selector:null,source_movement:false};}
export async function collectDurableCatalog(platform,options={}){
 const clock=options.clock||Date.now,start=clock(),budget=Math.max(1000,options.catalogBudgetMs||24000),io=options.passIO;
 if(!io)throw new Error('持久目录采集需要独立数据库写入者');
 let pass=await io.read(keyFor(platform)),oldGeneration=pass?.generation||null;
 if(pass&&pass.version!==8)throw new Error('未知目录游标版本');
 if(!pass)pass={version:8,id:crypto.randomUUID(),platform,started_at:iso(clock()),registry:{},discovery:newDiscovery(platform,clock()),measurement:null};
 if(pass.platform!==platform)throw new Error('目录游标来源身份不符');
 if(pass.discovery.complete&&clock()-Date.parse(pass.discovery.started_at)>=86400000){pass={...pass,id:crypto.randomUUID(),started_at:iso(clock()),discovery:newDiscovery(platform,clock()),measurement:null};}
 if(pass.measurement?.completed_at||pass.measurement&&clock()-Date.parse(pass.measurement.started_at)>DETAIL_SPAN_MS){if(!pass.measurement.archive_observation_id)pass.abandoned_measurements=[...(pass.abandoned_measurements||[]),{id:pass.measurement.id,started_at:pass.measurement.started_at,cursor:pass.measurement.cursor,scope_count:pass.measurement.ids.length,reason:'超过20分钟或未封存的旧暂存批次',ended_at:iso(clock())}].slice(-20);pass.measurement=null;}
 pass.generation=crypto.randomUUID();delete pass.last_error;delete pass.budget_until;
 await io.save(pass,[],oldGeneration);
 const stageGroups=new Map(),dirtyGroups=new Set();
 async function stageGroup(index){const key=stageGroupKey(platform,pass.measurement,index);if(stageGroups.has(key))return stageGroups.get(key);const pending=(async()=>{const stored=await io.read(key),groupIndex=Math.floor(index/STAGE_GROUP_SIZE);return stored?validateStageGroup(stored,pass,groupIndex):{version:9,platform,pass_id:pass.measurement.id,scope_hash:pass.measurement.scope_hash,group_index:groupIndex,group_size:STAGE_GROUP_SIZE,rows:{}};})();stageGroups.set(key,pending);return pending;}
 async function save(records=[]){
  const grouped=[];
  for(const key of dirtyGroups){const value=await stageGroups.get(key),{hash,...core}=value;value.hash=await durableHash(core);grouped.push({key,value});}
  await io.save(pass,[...records,...grouped],pass.generation);dirtyGroups.clear();
 }
 async function checkpoint(){await save();const error=new Error('官方完整范围正在分段采集');error.durable_checkpoint=passSummary(pass);throw error;}
 async function read(url){await io.heartbeat();return readOfficialRecord(url,{...options,timeout:8000});}
 try{
  while(!pass.discovery.complete){
   if(clock()-start+9000>budget)await checkpoint();
   const d=pass.discovery,current=directoryPage(platform,d.next_url);if(!current)throw new Error('持久目录下一页不是已观察的官方href');
   const parsed=parseDirectory(platform,await read(current.url));
   if(d.selector&&d.selector!==parsed.selector)throw new Error('目录排序改变；本次不混合两种范围');
   if(d.reported_pages!==null&&d.reported_pages!==parsed.pages||d.reported_total!==null&&parsed.total!==null&&d.reported_total!==parsed.total)d.source_movement=true;
   const before=d.pages[current.url];if(before&&JSON.stringify(before.ids)!==JSON.stringify(parsed.rows.map(r=>r.id)))d.source_movement=true;
   const otherIDs=new Set(Object.entries(d.pages).filter(([url])=>url!==current.url).flatMap(([,page])=>page.ids)),overlap=parsed.rows.filter(row=>otherIDs.has(row.id)).map(row=>row.id);
   if(overlap.length){d.source_movement=true;d.cross_page_duplicates={...(d.cross_page_duplicates||{}),[current.url]:overlap};}
   d.selector=parsed.selector;d.reported_pages=parsed.pages;d.reported_total=parsed.total;
   d.pages[current.url]={page:parsed.page,ids:parsed.rows.map(r=>r.id),trace:parsed.trace,source_reported_pages:parsed.pages,source_reported_total:parsed.total};
   for(const row of parsed.rows)pass.registry[row.id]={...row,first_seen_at:pass.registry[row.id]?.first_seen_at||row.discovery_read_at,last_seen_at:row.discovery_read_at};
   d.seen_ids=[...new Set([...d.seen_ids,...parsed.rows.map(r=>r.id)])];if(Object.keys(pass.registry).length>20000)throw new Error('发现目录超出当前容量上限；未宣称完整');
   d.next_url=parsed.next;d.complete=parsed.page===parsed.pages&&!parsed.next;if(d.complete)d.completed_at=iso(clock());
   if(d.complete){const evidence={version:8,platform,id:d.id,discovery:structuredClone(d)},value={...evidence,hash:await durableHash(evidence)};await save([{key:'own:discovery-pass:'+platform+':'+d.id,value,ignore:true}]);}else await save();
   await (options.sleeper||((ms)=>new Promise(resolve=>setTimeout(resolve,ms))))(150);
  }
  if(!pass.measurement){const ids=pass.discovery.seen_ids.slice().sort();pass.measurement={id:crypto.randomUUID(),started_at:iso(clock()),ids,cursor:0,scope_hash:await durableHash(ids),stage_encoding:'row-groups-v1',stage_group_size:STAGE_GROUP_SIZE};await save();}
  const m=pass.measurement;
  if(m.stage_encoding!==undefined&&(m.stage_encoding!=='row-groups-v1'||m.stage_group_size!==STAGE_GROUP_SIZE))throw new Error('未知持久采集分组编码');
  while(m.cursor<m.ids.length){
   if(clock()-start+10000>budget)await checkpoint();
   if(clock()-Date.parse(m.started_at)>DETAIL_SPAN_MS)throw new Error('全量字段读取跨度超过20分钟；下轮重读，不合并为同步小时榜');
   const cursor=m.cursor,slice=m.ids.slice(cursor,cursor+4),records=[],outcomes=await Promise.allSettled(slice.map(async(id,offset)=>{
    const rowKey='own:catalog-pass-row:'+platform+':'+m.id+':'+id,grouped=m.stage_encoding==='row-groups-v1',group=grouped?await stageGroup(cursor+offset):null,existing=grouped?group.rows[id]:await io.read(rowKey);
    if(existing){const row=validatePassRow(existing,pass,id);if(existing.hash!==await durableHash(row))throw new Error('持久采集行内容哈希不符');return row;}
    const row=parseDetail(platform,pass.registry[id],await read(pass.registry[id].candidate_url)),value={version:8,pass_id:m.id,hash:await durableHash(row),row};
    if(grouped){group.rows[id]=value;dirtyGroups.add(stageGroupKey(platform,m,cursor+offset));}else records.push({key:rowKey,value});return row;
   }));
   const firstFailure=outcomes.findIndex(r=>r.status==='rejected');m.cursor+=firstFailure<0?slice.length:firstFailure;
   if(records.length||firstFailure>=0||m.cursor===m.ids.length||m.cursor%STAGE_GROUP_SIZE===0)await save(records);
   if(firstFailure>=0)throw outcomes[firstFailure].reason;
   await (options.sleeper||((ms)=>new Promise(resolve=>setTimeout(resolve,ms))))(400);
  }
  await save();
  const stageKeys=m.stage_encoding==='row-groups-v1'?[...new Set(m.ids.map((id,index)=>stageGroupKey(platform,m,index)))]:m.ids.map(id=>'own:catalog-pass-row:'+platform+':'+m.id+':'+id),staged=io.readMany?await io.readMany(stageKeys):new Map(await Promise.all(stageKeys.map(async key=>[key,await io.read(key)])));
  if(m.stage_encoding==='row-groups-v1')for(let i=0;i<stageKeys.length;i++)await validateStageGroup(staged.get(stageKeys[i]),pass,i);
  const rows=[];for(let index=0;index<m.ids.length;index++){const id=m.ids[index],value=m.stage_encoding==='row-groups-v1'?staged.get(stageGroupKey(platform,m,index)).rows[id]:staged.get(stageKeys[index]),row=validatePassRow(value,pass,id);if(value.hash!==await durableHash(row))throw new Error('持久采集行内容哈希不符');rows.push(row);}
  if(rows.length<20)throw new Error('公开完整范围不足20个有效计数；保留成功版');
  const rowTimes=rows.map(r=>Date.parse(r.source_read_at)),span=Math.max(...rowTimes)-Math.min(...rowTimes);if(span>DETAIL_SPAN_MS)throw new Error('真实全量读取跨度超限，不发布完整小时榜');
  m.completed_at=iso(clock());await save();
  const d=pass.discovery,pageNos=new Set(Object.values(d.pages).map(p=>p.page)),directoryComplete=d.complete&&pageNos.size===d.reported_pages&&[...pageNos].every(p=>p>=1&&p<=d.reported_pages),totalCovered=d.reported_total===null||m.ids.length>=d.reported_total;
  return {platform,language:'source_languages',source_kind:'official_work_details',source_url:sourceById(platform).url,rows,
   metric:{field:'viewCount',label:'官网原始计数字段',precision:'public_integer',growth_supported:true,ranking_mode:'counter',semantic_version:platform+'.viewCount.work-detail-public-v1',meaning:'逐作品读取官网公开整数，按真实窗口观测增长；来源未说明它与展示约值的换算或全网真实播放统计定义。'},
   coverage:{kind:'durable_public_directory',label:'官方公开目录逐页发现、逐作品读取',read_complete:true,candidate_count:rows.length,declared_scope_count:m.ids.length,measured_count:rows.length,discovered_registry_count:Object.keys(pass.registry).length,pages_read:pageNos.size,total_pages:d.reported_pages,total_declared:d.reported_total,source_movement:d.source_movement,public_directory_complete:directoryComplete&&totalCovered&&!d.source_movement,declared_scope_complete:true,platform_catalogue_complete:false,scope_version:m.scope_hash,discovery_pass_id:d.id,measurement_pass_id:m.id,started_at:m.started_at,completed_at:m.completed_at,field_span_seconds:span/1000,max_capture_span_seconds:DETAIL_SPAN_MS/1000,rank_scope:'本次实际遍历的官网公开目录身份集合；尚未证明包含平台未公开的所有作品'}};
 }catch(error){if(!error.durable_checkpoint){pass.last_error=error.name==='AbortError'?'官网读取超时':String(error.message).slice(0,200);if(error.budget_until)pass.budget_until=error.budget_until;await save();}throw error;}
}

import {BOARDS,sourceUrl,boardUrl,normalizePublic,validDate,authorizedWriter,nativeEntryUrl} from './rankings.mjs';
import {calendarDate,shiftCalendarDate} from './calendar-period.mjs';

export const MANJU_BOARDS=BOARDS;
export const MANJU_PREFIX='manju5:';
const SNAPSHOT_PREFIX=MANJU_PREFIX+'snapshot:';
const LOCK=MANJU_PREFIX+'lock:provider';
const BACKOFF=MANJU_PREFIX+'provider-backoff';
const PHYSICAL_LIMIT=128*1024,RAW_LIMIT=80*1024,SHORT_COOLDOWN=20000,LEASE=30000;
const MIN_PROVIDER_BACKOFF=600000,MAX_PROVIDER_BACKOFF=86400000,MAX_DATE_MS=8640000000000000;
const encoder=new TextEncoder();
const json=(value,status=200,headers={})=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store',...headers}});
const sha=async value=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',typeof value==='string'?encoder.encode(value):value))].map(byte=>byte.toString(16).padStart(2,'0')).join('');
const hashJSON=value=>sha(JSON.stringify(value));
const failure=(code,detail,status=502,extra={})=>Object.assign(new Error(detail),{code,detail,status,...extra});
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
function deadline(at,delay){const until=at+delay;if(!Number.isSafeInteger(at)||!Number.isSafeInteger(delay)||delay<0||!Number.isSafeInteger(until)||Math.abs(until)>MAX_DATE_MS)throw failure('MANJU_CLOCK_INVALID','保存冷却的时钟无效',503);return until;}
function retryAfterDelay(hint,at){
 const text=typeof hint==='string'?hint.trim():'';let delay=MIN_PROVIDER_BACKOFF;
 if(/^\d+$/.test(text)){const seconds=Number(text);if(Number.isSafeInteger(seconds))delay=seconds>=MAX_PROVIDER_BACKOFF/1000?MAX_PROVIDER_BACKOFF:seconds*1000;}
 else if(text){const retryAt=Date.parse(text),difference=retryAt-at;if(Number.isSafeInteger(retryAt)&&Number.isSafeInteger(difference))delay=difference;}
 return Math.max(MIN_PROVIDER_BACKOFF,Math.min(MAX_PROVIDER_BACKOFF,delay));
}
function boardFor(id){return BOARDS.find(board=>board.id===id)||null;}
export function manjuRetention(at=Date.now()){const today=calendarDate(at);return {from_date:shiftCalendarDate(today,-29),to_date:today,timezone:'America/New_York',days:30};}
function checkedDate(date,at){const range=manjuRetention(at);if(!validDate(date))throw failure('MANJU_DATE_INVALID','日期格式无效',400);if(date<range.from_date||date>range.to_date)throw failure('MANJU_DATE_EXPIRED','所选日期不在最近30个纽约自然日范围内',410);return date;}
async function get(binding,key){const row=await binding.prepare('SELECT value FROM ranking_state WHERE key=?').bind(key).first();return row?JSON.parse(row.value):null;}
function valueText(value){const text=JSON.stringify(value);if(encoder.encode(text).byteLength>=PHYSICAL_LIMIT)throw failure('MANJU_VALUE_TOO_LARGE','榜单记录超出保存范围，已保留旧榜');return text;}
function guarded(binding,key,value,token,at,ignore=false){
 return binding.prepare('INSERT '+(ignore?'OR IGNORE ':'')+'INTO ranking_state(key,value) SELECT ?,? WHERE EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,\'$.token\')=? AND json_extract(value,\'$.until\')>?)'+(ignore?'':' ON CONFLICT(key) DO UPDATE SET value=excluded.value')).bind(key,valueText(value),LOCK,token,at);
}
function normalized(board,date,payload){
 if(payload?.data?.pagination?.page!==1||payload?.data?.pagination?.size!==5)throw failure('MANJU_PUBLIC_RANGE_CHANGED','公开榜范围改变，已保留旧榜');
 const source=normalizePublic(board,date,payload);
 return {...source,rows:source.rows.map((row,index)=>({...row,language_code:typeof payload.data.items[index].language==='string'?payload.data.items[index].language:null}))};
}
export function validateManjuSnapshotCore(snapshot,key,{board=null,date=null,hashJSON:jsonDigest,hashBytes:bytesDigest}={}){
 if(typeof jsonDigest!=='function'||typeof bytesDigest!=='function')throw failure('MANJU_VALIDATOR_UNAVAILABLE','榜单同步校验器不可用',503);
 const digest=(fn,value)=>{const result=fn(value);if(typeof result!=='string'||!/^[a-f0-9]{64}$/.test(result))throw failure('MANJU_VALIDATOR_HASH','榜单同步校验器没有返回有效摘要',503);return result;};
 if(!snapshot||snapshot.version!==13||snapshot.kind!=='manju-public-top5-v1'||key!==SNAPSHOT_PREFIX+snapshot.id)throw failure('MANJU_SAVED_SCHEMA','保存榜单格式无效',503);
 const expected=board||boardFor(snapshot.board_id);if(!expected||snapshot.board_id!==expected.id||date!==null&&snapshot.source_date!==date)throw failure('MANJU_SAVED_IDENTITY','保存榜单身份或日期不符',503);
 if(!validDate(snapshot.source_date)||snapshot.board_date!==snapshot.source_date||snapshot.period!=='day'||snapshot.source_statistics_timezone!==null||snapshot.source_api!==sourceUrl(expected,snapshot.source_date)||snapshot.source_url!==boardUrl(expected,snapshot.source_date))throw failure('MANJU_SAVED_SCOPE','保存榜单来源或口径不符',503);
 const {integrity_sha256,...core}=snapshot;if(!/^[a-f0-9]{64}$/.test(integrity_sha256||'')||digest(jsonDigest,core)!==integrity_sha256)throw failure('MANJU_SAVED_HASH','保存榜单校验失败',503);
 const raw=snapshot.raw_response,bytes=typeof raw?.text==='string'?encoder.encode(raw.text):null;
 if(!bytes||bytes.byteLength>RAW_LIMIT||raw.bytes!==bytes.byteLength||raw.status!==200||raw.sha256!==digest(bytesDigest,bytes))throw failure('MANJU_RAW_HASH','原始榜单证据缺失或校验失败',503);
 const times=[snapshot.trace?.request_started_at,snapshot.trace?.response_headers_received_at,snapshot.trace?.response_completed_at,snapshot.captured_at].map(Date.parse);
 if(times.some(time=>!Number.isFinite(time))||times.some((time,index)=>index&&time<times[index-1])||snapshot.saved_date_ny!==calendarDate(times[3])||snapshot.trace.statistics_updated_at!==null)throw failure('MANJU_SAVED_CLOCK','保存榜单时钟无效',503);
 let payload;try{payload=JSON.parse(raw.text);}catch{throw failure('MANJU_RAW_JSON','原始榜单证据无法读取',503);}
 const n=normalized(expected,snapshot.source_date,payload);
 if(!same(snapshot.rows,n.rows)||snapshot.rank_fingerprint!==digest(jsonDigest,{board_id:expected.id,source_date:snapshot.source_date,rows:n.rows}))throw failure('MANJU_ROWS_EVIDENCE','保存榜单与原始证据不符',503);
 valueText(snapshot);return snapshot;
}
export async function validateManjuSnapshot(snapshot,key,{board=null,date=null}={}){
 const {integrity_sha256,...core}=snapshot||{},raw=typeof snapshot?.raw_response?.text==='string'?encoder.encode(snapshot.raw_response.text):null;
 const texts=[JSON.stringify(core),JSON.stringify({board_id:snapshot?.board_id,source_date:snapshot?.source_date,rows:snapshot?.rows})];
 const digests=new Map(await Promise.all([...new Set(texts)].map(async text=>[text,await sha(text)]))),rawDigest=raw?await sha(raw):null;
 return validateManjuSnapshotCore(snapshot,key,{board,date,hashJSON:value=>digests.get(JSON.stringify(value)),hashBytes:bytes=>raw&&bytes.byteLength===raw.byteLength&&bytes.every((byte,index)=>byte===raw[index])?rawDigest:null});
}
async function cooldown(binding,boardId,at){
 const [lock,backoff,status]=await Promise.all([get(binding,LOCK),get(binding,BACKOFF),boardId?get(binding,MANJU_PREFIX+'status:'+boardId):null]);
 const until=Math.max(Number.isSafeInteger(lock?.until)?lock.until:0,Number.isSafeInteger(backoff?.until)?backoff.until:0);
 return {...status,cooldown_until:until>at?new Date(until).toISOString():null,...(until>at&&backoff?.until===until?{cooldown_reason:backoff.reason}:{}),retry_after:Math.max(0,Math.ceil((until-at)/1000))};
}
async function resolveEntry(binding,board,row,options){
 // A Manju id is not silently decoded or treated as an official work id.
 // A separately evidenced identity map (or an injected trusted resolver) is
 // required before an exact existing owned-cache lookup can occur.
 const mapping=options.resolveOfficialIdentity?await options.resolveOfficialIdentity({board,row}):await get(binding,MANJU_PREFIX+'identity:'+board.id+':'+row.id);
 if(!mapping||mapping.source_id!==row.id||mapping.platform!==board.platform||mapping.language!==row.language_code||mapping.original_title!==row.original_title||typeof mapping.work_id!=='string'||!mapping.work_id||mapping.work_id.length>400||typeof mapping.evidence_url!=='string'||!mapping.evidence_url.startsWith('https://'))return null;
 const entry=await get(binding,'own:link:'+board.platform+':'+mapping.language+':'+mapping.work_id);
 if(!entry||entry.status!=='verified'||entry.platform!==board.platform||entry.work_id!==mapping.work_id||entry.original_title!==row.original_title||entry.language!==mapping.language||entry.kind!=='platform_episode'||entry.episode_number!==1||!Number.isFinite(Date.parse(entry.checked_at))||nativeEntryUrl(board,entry.url)!==entry.url)return null;
 let identityInPath=false;try{identityInPath=new URL(entry.url).pathname.split('/').some(segment=>decodeURIComponent(segment).split(/[-_]/).includes(mapping.work_id));}catch{}
 if(!identityInPath)return null;
 return {url:entry.url,kind:entry.kind,checked_at:entry.checked_at,evidence_url:entry.evidence_url||null,identity_evidence:mapping.evidence_url};
}
async function outward(binding,snapshot,board,options){
 const rows=[];for(const row of snapshot.rows){let entry=null;try{entry=await resolveEntry(binding,board,row,options);}catch{}rows.push({...row,entry_url:entry?.url||null,entry_kind:entry?.kind||null,entry_checked_at:entry?.checked_at||null});}
 const {raw_response,...rest}=snapshot;return {...rest,raw_response:{sha256:raw_response.sha256,bytes:raw_response.bytes,status:raw_response.status},rows};
}
async function savedBoard(binding,board,date,options){
 const prefix=SNAPSHOT_PREFIX+board.id+':'+date+':',row=await binding.prepare('SELECT key,value FROM ranking_state WHERE key>=? AND key<? ORDER BY key DESC LIMIT 1').bind(prefix,prefix+'\uffff').first();
 if(!row)return null;return validateManjuSnapshot(JSON.parse(row.value),row.key,{board,date});
}
async function readPublic(board,date,{fetcher,clock}){
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),12000),started=clock();
 try{
  const response=await fetcher(sourceUrl(board,date),{headers:{Accept:'application/json'},redirect:'manual',signal:controller.signal}),headersAt=clock();
  if(!response.ok){let cooldownMs=0;if(response.status===403)cooldownMs=3600000;if(response.status===429)cooldownMs=retryAfterDelay(response.headers.get('Retry-After'),headersAt);throw failure('MANJU_SOURCE_HTTP','来源暂时无法读取，已保留旧榜',response.status===403||response.status===429?429:502,{source_status:response.status,cooldownMs});}
  if(!response.body?.getReader)throw failure('MANJU_SOURCE_BODY','来源没有返回榜单正文');
  const reader=response.body.getReader(),parts=[];let size=0;
  while(true){const part=await reader.read();if(part.done)break;size+=part.value.byteLength;if(size>RAW_LIMIT){await reader.cancel();throw failure('MANJU_RAW_TOO_LARGE','来源响应超出前5名保存范围');}parts.push(part.value);}
  const bytes=new Uint8Array(size);let offset=0;for(const part of parts){bytes.set(part,offset);offset+=part.byteLength;}
  const complete=clock();let text,payload;try{text=new TextDecoder('utf-8',{fatal:true}).decode(bytes);payload=JSON.parse(text);}catch{throw failure('MANJU_SOURCE_JSON','来源没有返回有效榜单');}
  const n=normalized(board,date,payload);
  return {normalized:n,raw_response:{text,sha256:await sha(bytes),bytes:size,status:response.status},trace:{request_started_at:new Date(started).toISOString(),response_headers_received_at:new Date(headersAt).toISOString(),response_completed_at:new Date(complete).toISOString(),http_date:response.headers.get('Date'),statistics_updated_at:null}};
 }finally{clearTimeout(timer);}
}
function checkRevision(previous,current){
 if(!previous)return;if(current.rows.length<previous.rows.length)throw failure('MANJU_RANGE_REDUCED','公开记录减少，已保留旧榜');
 const old=new Map(previous.rows.map(row=>[row.id,row]));
 if(current.rows.some(row=>{const prior=old.get(row.id);return prior&&(row.delta.value<prior.delta.value||row.total.value<prior.total.value);}))throw failure('MANJU_COUNTER_ROLLBACK','来源数字回退，已保留旧榜');
}
async function fetchBoard(binding,board,date,options){
 const {clock}=options,at=clock(),cooling=await cooldown(binding,board.id,at);
 if(cooling.retry_after>0)return json({detail:'请稍后再试',status:cooling},429,{'Retry-After':String(cooling.retry_after)});
 const token=crypto.randomUUID(),claim=await binding.prepare("INSERT INTO ranking_state(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value WHERE json_extract(ranking_state.value,'$.until')<=?").bind(LOCK,valueText({token,board_id:board.id,until:deadline(at,LEASE)}),at).run();
 if(!(claim.meta?.changes>0))return json({detail:'正在读取或刚刚读取过，请稍后再试'},429,{'Retry-After':'20'});
 try{
  const previous=await savedBoard(binding,board,date,options),read=await readPublic(board,date,options),captured=clock();checkRevision(previous,read.normalized);
  const capturedAt=new Date(captured).toISOString(),id=board.id+':'+date+':'+capturedAt+':'+token,core={version:13,kind:'manju-public-top5-v1',id,board_id:board.id,source_name:'漫剧有数',source_date:date,board_date:date,period:'day',source_statistics_timezone:null,publisher_update_time:'12:00',publisher_update_timezone:null,source_url:boardUrl(board,date),source_api:sourceUrl(board,date),captured_at:capturedAt,saved_date_ny:calendarDate(captured),coverage:{public_limit:5,record_count:read.normalized.rows.length,publisher_reported_total:JSON.parse(read.raw_response.text).data.pagination.total??null},rows:read.normalized.rows,raw_response:read.raw_response,trace:read.trace,rank_fingerprint:await hashJSON({board_id:board.id,source_date:date,rows:read.normalized.rows})},snapshot={...core,integrity_sha256:await hashJSON(core)},snapshotKey=SNAPSHOT_PREFIX+id;
  valueText(snapshot);
  await validateManjuSnapshot(snapshot,snapshotKey,{board,date});
  const commitAt=clock(),until=deadline(commitAt,SHORT_COOLDOWN),status={last_attempt_at:capturedAt,last_success_at:capturedAt,last_error:null,source_date:date,snapshot_id:id};
  const records=await binding.batch([guarded(binding,snapshotKey,snapshot,token,commitAt,true),guarded(binding,MANJU_PREFIX+'status:'+board.id,status,token,commitAt),guarded(binding,LOCK,{token,board_id:board.id,until},token,commitAt)]);
  if(!(records.at(-1)?.meta?.changes>0))throw failure('MANJU_WRITER_LOST','此次读取的写入权已失效，保留旧榜',409);
  return json({ok:true,snapshot:await outward(binding,snapshot,board,options),status:{...status,cooldown_until:new Date(until).toISOString()}});
 }catch(error){
  if(error.code==='RUNTIME_STOPPING')return json({detail:'服务正在停止，未保存此次读取'},503);
  if(error.code==='MANJU_WRITER_LOST')return json({detail:error.detail},409);
  const ended=clock(),completed=new Date(ended).toISOString(),reason=error.name==='AbortError'?'来源读取超时，已保留旧榜':error.detail||(/^(来源|公开|作品|累计)/.test(error.message||'')?error.message:'来源暂时无法读取，已保留旧榜'),until=deadline(ended,SHORT_COOLDOWN);
  const records=[guarded(binding,MANJU_PREFIX+'status:'+board.id,{last_attempt_at:completed,last_error:reason,last_failed_date:date},token,ended),guarded(binding,MANJU_PREFIX+'attempt:'+completed+':'+token,{board_id:board.id,source_date:date,completed_at:completed,status:'failed',code:error.code||'MANJU_SOURCE_FAILED',source_status:error.source_status??null},token,ended)];
  if(error.cooldownMs>0)records.push(guarded(binding,BACKOFF,{until:deadline(ended,error.cooldownMs),reason:'来源限制访问',source_status:error.source_status},token,ended));
  records.push(guarded(binding,LOCK,{token,board_id:board.id,until},token,ended));
  try{await binding.batch(records);}catch(writeError){if(writeError.code==='RUNTIME_STOPPING')return json({detail:'服务正在停止，未保存此次读取'},503);throw writeError;}
  return json({detail:reason,previous_snapshot_retained:true,source_status:error.source_status??null},error.status||502);
 }
}
export async function handleManjuRequest(request,binding,options={}){
 const clock=options.clock||(()=>Date.now()),settings={...options,clock,fetcher:options.fetcher||fetch};
 try{
  const url=new URL(request.url),path=url.pathname,at=clock();
  if(request.method==='GET'&&path==='/api/manju/overview'){
   if([...url.searchParams.keys()].length)throw failure('MANJU_QUERY_FIELDS','不支持的查询参数',400);
   const retention=manjuRetention(at),dates=[];
   for(const board of BOARDS){const prefix=SNAPSHOT_PREFIX+board.id+':',rows=(await binding.prepare("SELECT json_extract(value,'$.source_date') AS source_date,MAX(json_extract(value,'$.captured_at')) AS captured_at,COUNT(*) AS versions FROM ranking_state WHERE key>=? AND key<? GROUP BY json_extract(value,'$.source_date') ORDER BY source_date DESC").bind(prefix+retention.from_date+':',prefix+retention.to_date+':\uffff').all()).results||[];dates.push(...rows.map(row=>({board_id:board.id,...row})));}
   return json({boards:BOARDS,can_update:await authorizedWriter(request,options.access),today:retention.to_date,retention,dates,source_statistics_timezone:null,publisher_update_time:'12:00',publisher_update_timezone:null,manual_only:true,weekly:{available:false,reason:'尚未取得已核实的来源周榜数据'}});
  }
  if(request.method==='GET'&&path==='/api/manju/board'){
   if([...url.searchParams.keys()].some(key=>!['board_id','date'].includes(key)))throw failure('MANJU_QUERY_FIELDS','不支持的查询参数',400);
   const board=boardFor(url.searchParams.get('board_id'));if(!board)throw failure('MANJU_BOARD_INVALID','榜单不存在',400);
   const date=checkedDate(url.searchParams.get('date')||calendarDate(at),at),snapshot=await savedBoard(binding,board,date,settings);
   return json({board,snapshot:snapshot?await outward(binding,snapshot,board,settings):null,status:await cooldown(binding,board.id,at),retention:manjuRetention(at),requested_date:date});
  }
  if(request.method==='POST'&&path==='/api/manju/fetch'){
   if(!await authorizedWriter(request,options.access))return json({detail:'没有更新权限'},403);
   const origin=request.headers.get('Origin');if(request.headers.get('Sec-Fetch-Site')==='cross-site'||origin&&origin!==url.origin)return json({detail:'请通过本站更新'},403);
   if([...url.searchParams.keys()].length)throw failure('MANJU_QUERY_FIELDS','不支持的查询参数',400);
   const text=await request.text();if(encoder.encode(text).byteLength>2000)throw failure('MANJU_INPUT_TOO_LARGE','请求过大',413);
   let input;try{input=JSON.parse(text);}catch{throw failure('MANJU_INPUT_JSON','提交内容无效',400);}
   if(!input||typeof input!=='object'||Array.isArray(input)||Object.keys(input).some(key=>!['board_id','date'].includes(key)))throw failure('MANJU_INPUT_FIELDS','只接受榜单和日期',400);
   const board=boardFor(input.board_id);if(!board)throw failure('MANJU_BOARD_INVALID','榜单不存在',400);checkedDate(input.date,at);
   return await fetchBoard(binding,board,input.date,settings);
  }
  return json({detail:'接口不存在'},404);
 }catch(error){return json({detail:error.code==='RUNTIME_STOPPING'?'服务正在停止':error.detail||'榜单服务暂时不可用',code:error.code||'MANJU_SERVICE_ERROR'},error.status||503);}
}

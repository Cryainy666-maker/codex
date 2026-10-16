import initial from './initial-data.mjs';
import verifiedLinks from './verified-links.mjs';

export const BOARDS = [
  {id:'tiktok-play',platform:'tiktok',name:'TikTok',metric:'play',color:'#a18cff',mark:'♪'},
  {id:'reelshort-play',platform:'reelshort',name:'ReelShort',metric:'play',color:'#fb668c',mark:'R'},
  {id:'dramabox-play',platform:'dramabox',name:'DramaBox',metric:'play',color:'#5f9eff',mark:'D'},
  {id:'dramawave-play',platform:'dramawave',name:'DramaWave',metric:'play',color:'#54c7ef',mark:'W'},
  {id:'goodshort-play',platform:'goodshort',name:'GoodShort',metric:'play',color:'#62d6a6',mark:'G'},
  {id:'shortmax-play',platform:'shortmax',name:'ShortMax',metric:'play',color:'#ff9a62',mark:'S'},
  {id:'netshort-collection',platform:'netshort',name:'NetShort',metric:'collection',color:'#53d9c2',mark:'N'},
  {id:'freereels-collection',platform:'freereels',name:'FreeReels',metric:'collection',color:'#efbd67',mark:'F'}
];
const ORIGIN='https://www.manjuyoushu.com';
const PREFIX='/api/os-wangwen/workbench';
const HOUR_REASON='来源提供日榜，未公开小时播放／收藏口径';
export const localDate = (date=new Date()) => {
  const parts=Object.fromEntries(new Intl.DateTimeFormat('en-US',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(date).map(p=>[p.type,p.value]));
  return parts.year+'-'+parts.month+'-'+parts.day;
};
export function validDate(value){
  return typeof value==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&Number.isFinite(Date.parse(value+'T00:00:00Z'))&&new Date(value+'T00:00:00Z').toISOString().slice(0,10)===value;
}
export function boardUrl(board,date){
  return ORIGIN+(board.platform==='tiktok'?'/tk-dramas':'/dramas')+'?'+new URLSearchParams({period:'day',rank:board.metric==='play'?'play':'collection',platform:board.platform,date,page:'1',pageSize:'20'});
}
export function sourceUrl(board,date){
  return ORIGIN+PREFIX+(board.platform==='tiktok'?'/tiktok/rankings':'/rankings')+'?'+new URLSearchParams({date,lang:'zh',page:'1',size:'5',...(board.platform==='tiktok'?{rank_type:'day_play_increment'}:{period:'day',rank_type:board.metric+'_delta',platform:board.platform})});
}
const detailUrl=(board,id)=>ORIGIN+(board.platform==='tiktok'?'/tk-dramas/':'/dramas/')+encodeURIComponent(id);
export function safeLink(value){
  try{const u=new URL(value);if(u.protocol!=='https:'||u.username||u.password||u.port||!u.hostname.includes('.')||/^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(u.hostname)||u.hostname.includes(':'))return null;return u.href;}catch{return null;}
}
export function parseDisplayedCount(raw){
  if(typeof raw!=='string')throw new Error('截图数值缺失');
  const match=raw.replaceAll(',','').trim().match(/^(\d+(?:\.\d+)?)(万|亿)?$/);
  if(!match)throw new Error('无法核对截图数值：'+raw);
  return {raw,value:Number(match[1])*(match[2]==='亿'?1e8:match[2]==='万'?1e4:1),precision:match[2]?'display_rounded':'display_integer'};
}
export const displayCount=value=>{
  if(value==null)return '—';
  if(value>=1e8)return (value/1e8).toFixed(2)+'亿';
  if(value>=1e4)return (value/1e4).toFixed(2)+'万';
  return Number(value).toLocaleString('zh-CN');
};
const metric=value=>{
  if(!Number.isSafeInteger(value)||value<0)throw new Error('来源数值不是有效的非负整数');
  return {raw:displayCount(value),value,precision:'publisher_numeric'};
};
const text=(value,max=500)=>typeof value==='string'?value.trim().slice(0,max):null;
const language=value=>({en:'英语',en_US:'英语',ENGLISH:'英语','en-US':'美式英语',es:'西班牙语',es_MX:'西班牙语','es-MX':'西班牙语',pt:'葡萄牙语',pt_BR:'葡萄牙语','pt-BR':'葡萄牙语',th:'泰语','th-TH':'泰语',id:'印尼语','id-ID':'印尼语',vi:'越南语','vi-VN':'越南语',ja:'日语','ja-JP':'日语','zh-TW':'繁体中文'}[value]||text(value,40));
export function normalizePublic(board,date,payload){
  if(payload?.code!==200||!payload.data?.board||!Array.isArray(payload.data.items))throw new Error('来源没有返回公开榜单');
  const data=payload.data,expected=board.platform==='tiktok'?'day_play_increment':board.metric+'_delta';
  if(data.board.rank_type!==expected||data.board.data_updated_at!==date)throw new Error('来源统计日期或指标不符；保留旧榜');
  if(data.board.selected_platforms?.length!==1||data.board.selected_platforms[0]!==board.platform)throw new Error('来源平台不匹配');
  if(data.items.length<1||data.items.length>5)throw new Error('公开范围改变或榜单为空；保留旧榜');
  const ids=new Set();
  const rows=data.items.map((item,index)=>{
    if(item.rank_no!==index+1||item.platform!==board.platform||typeof item.id!=='string'||!item.id.trim()||item.id.length>400||ids.has(item.id))throw new Error('作品身份或排名顺序无效');
    ids.add(item.id);
    const delta=metric(item.trend_cnt),total=metric(board.metric==='play'?item.play_count:item.collection_count);
    if(total.value<delta.value)throw new Error('累计量小于日增量；保留旧榜');
    return {id:item.id,rank:item.rank_no,title_zh:text(item.title)||text(item.original_name)||'未提供剧名',original_title:text(item.original_name),language:language(item.language),episodes:Number.isSafeInteger(item.episode_count)?item.episode_count:null,tags:(item.topics||[]).map(t=>text(t.name||t.code,60)).filter(Boolean).slice(0,12),account:null,company:null,delta,total,source_detail_url:detailUrl(board,item.id),entry_url:null,hourly_delta:null};
  });
  if(rows.some((row,i)=>i&&rows[i-1].delta.value<row.delta.value))throw new Error('来源增量未按排名降序');
  return {board_id:board.id,board_date:date,source_kind:'api',source_name:'漫剧有数 · 公开榜',source_url:boardUrl(board,date),source_api:sourceUrl(board,date),source_granularity:'day',coverage:'公开前 '+rows.length+' 名',rows};
}
async function readPublicJson(url,fetcher=fetch){
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),12000);
  try{
    const response=await fetcher(url,{headers:{Accept:'application/json'},redirect:'manual',signal:controller.signal});
    if(!response.ok)throw new Error('来源访问失败（HTTP '+response.status+'）');
    const reader=response.body.getReader(),chunks=[];let size=0;
    while(true){const part=await reader.read();if(part.done)break;size+=part.value.byteLength;if(size>800000){await reader.cancel();throw new Error('来源响应超出公开样本范围');}chunks.push(part.value);}
    const bytes=new Uint8Array(size);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}
    return JSON.parse(new TextDecoder().decode(bytes));
  }finally{clearTimeout(timer);}
}
export async function fetchPublicBoard(board,date,{fetcher=fetch}={}){
  const snapshot=normalizePublic(board,date,await readPublicJson(sourceUrl(board,date),fetcher));
  const errors=[];
  for(let i=0;i<snapshot.rows.length;i+=3){
    await Promise.all(snapshot.rows.slice(i,i+3).map(async row=>{
      try{
        const path=PREFIX+(board.platform==='tiktok'?'/tiktok/dramas/detail/':'/dramas/detail/')+encodeURIComponent(row.id)+'?lang=zh';
        const response=await readPublicJson(ORIGIN+path,fetcher),d=response.data;
        if(response.code!==200||!d||d.id!==row.id||d.platform&&d.platform!==board.platform)throw new Error('资料详情身份不符');
        row.entry_url=nativeEntryUrl(board,d.detail_url);
        if(board.platform==='tiktok'){row.account=text(d.nickname,120);row.title_zh=text(d.video_name)||row.title_zh;}
        else{row.title_zh=text(d.name?.zh)||row.title_zh;row.original_title=text(d.name?.original)||row.original_title;}
        // Detail counters are intentionally not used to overwrite a dated ranking.
        if(!row.entry_url)errors.push('第'+row.rank+'名暂无已核实作品入口');
      }catch{errors.push('第'+row.rank+'名资料链接补全失败，保留原榜详情入口');}
    }));
  }
  return {...snapshot,link_notes:errors,captured_at:new Date().toISOString()};
}
const response=(value,status=200,headers={})=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store',...headers}});
const digest=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(value))))).map(n=>n.toString(16).padStart(2,'0')).join('');
const snapshotMeta=s=>({id:s.id,date:s.board_date,kind:s.source_kind,count:s.rows.length,captured_at:s.captured_at,coverage:s.coverage});
const OFFICIAL_HOSTS={tiktok:['tiktok.com'],netshort:['netshort.com'],reelshort:['reelshort.com'],goodshort:['goodshort.com'],dramabox:['dramabox.com','dramaboxdb.com'],dramawave:['mydramawave.com'],shortmax:['shortmax.app','shorttv.live'],freereels:['free-reels.com']};
const WORK_PATHS={
  tiktok:/^\/@[^/]+\/video\/\d+\/?$/,
  netshort:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?episode\/[^/]+(?:\/[^/]+)?\/?$/i,
  reelshort:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?(?:episodes\/episode-\d+-[^/]+|movie\/[^/]+)\/?$/i,
  goodshort:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?(?:episode\/[^/]+\/\d+[-\w]*|drama\/[^/]+)\/?$/i,
  dramabox:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?(?:drama|video|episode)\/[^/]+(?:\/[^/]+)?\/?$/i,
  dramawave:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?(?:drama|video|episode|series)\/[^/]+(?:\/[^/]+)?\/?$/i,
  shortmax:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?(?:drama|video|episode)\/[^/]+(?:\/[^/]+)?\/?$/i,
  freereels:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?(?:drama|video|episode|series)\/[^/]+(?:\/[^/]+)?\/?$/i
};
export function nativeEntryUrl(board,value){
  const safe=safeLink(value);if(!safe||!board)return null;
  const url=new URL(safe),host=url.hostname.replace(/^www\./,'');
  return (OFFICIAL_HOSTS[board.platform]||[]).some(h=>host===h||host.endsWith('.'+h))&&WORK_PATHS[board.platform]?.test(url.pathname)?safe:null;
}
function youtubeVideoUrl(url){const host=url.hostname.replace(/^www\./,''),id=host==='youtu.be'?url.pathname.slice(1):url.pathname==='/watch'?url.searchParams.get('v'):url.pathname.match(/^\/shorts\/([\w-]{11})\/?$/)?.[1];return ['youtu.be','youtube.com'].includes(host)&&/^[\w-]{11}$/.test(id||'');}
export function validateEntry(board,row,input){
  if(!input||input.work_id!==row.id||input.original_title!==row.original_title||input.language!==row.language)throw new Error('作品、原名或语言版本不匹配');
  if(!['platform_episode','platform_clip','official_clip'].includes(input.kind))throw new Error('观看入口类型无效');
  const url=safeLink(input.url),evidence=safeLink(input.evidence_url);
  if(!url||!evidence||typeof input.verified_title!=='string'||!input.verified_title.trim()||input.verified_title.length>600)throw new Error('观看入口证据无效');
  const host=new URL(url).hostname.replace(/^www\./,''),evidenceHost=new URL(evidence).hostname.replace(/^www\./,'');
  const hosts=OFFICIAL_HOSTS[board.platform]||[],native=hosts.some(h=>host===h||host.endsWith('.'+h));
  if(input.kind==='platform_episode'&&!native)throw new Error('作品入口必须是对应平台官方域名');
  if(input.kind!=='platform_episode'&&!native&&!['youtube.com','youtu.be'].includes(host))throw new Error('片段入口不在支持的平台');
  if(native&&!nativeEntryUrl(board,url)||!native&&!youtubeVideoUrl(new URL(url)))throw new Error('观看入口必须指向作品或视频，不能使用首页、会员或资料页');
  if(evidenceHost!==host&&!(host==='youtu.be'&&evidenceHost==='youtube.com'))throw new Error('证据和观看平台不一致');
  return {work_id:row.id,board_id:board.id,original_title:row.original_title,language:row.language,url,kind:input.kind,evidence_url:evidence,verified_title:input.verified_title,verified_at:new Date().toISOString()};
}
export async function authorizedWriter(request,access={}){
  if(access.localPreview===true)return true;
  const userId=request.headers.get('oai-authenticated-user-id'),email=request.headers.get('oai-authenticated-user-email');
  if(userId&&email&&typeof access.ownerEmail==='string'&&email.trim().toLowerCase()===access.ownerEmail.trim().toLowerCase())return true;
  const header=request.headers.get('X-Ranking-Service-Authorization')||'',token=header.startsWith('Bearer ')?header.slice(7):'';
  if(token.length<20||token.length>2000||!/^[a-f0-9]{64}$/.test(access.serviceTokenHash||''))return false;
  const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(token)),hash=Array.from(new Uint8Array(bytes)).map(n=>n.toString(16).padStart(2,'0')).join('');
  let difference=0;for(let i=0;i<64;i++)difference|=hash.charCodeAt(i)^access.serviceTokenHash.charCodeAt(i);
  return difference===0;
}
class Store{
  constructor(binding,{readOnly=false}={}){if(!binding)throw new Error('榜单数据库尚未就绪');this.db=binding;this.readOnly=readOnly;this.bundledArchive=null;}
  async usesBundledArchive(){
    if(!this.readOnly)return false;
    this.bundledArchive??=this.db.prepare("SELECT key FROM ranking_state WHERE key GLOB 'seed:*' OR key GLOB 'meta:*' OR key GLOB 'snapshot:*' OR key GLOB 'link:*' LIMIT 1").bind().first().then(row=>!row);
    return this.bundledArchive;
  }
  async get(key){
    if(!await this.usesBundledArchive()){const row=await this.db.prepare('SELECT value FROM ranking_state WHERE key=?').bind(key).first();return row?JSON.parse(row.value):null;}
    // The retired archive can show the bundled historical evidence without
    // turning a visitor's GET into a database initialization or a fresh read.
    if(key==='plan')return {status:'retired',timezone:'Asia/Shanghai',time:null,automation_id:null};
    if(key.startsWith('snapshot:'))return structuredClone(initial.snapshots.find(snapshot=>snapshot.id===key.slice('snapshot:'.length))||null);
    if(key.startsWith('meta:')&&BOARDS.some(board=>key==='meta:'+board.id)){
      const snapshots=initial.snapshots.filter(snapshot=>key==='meta:'+snapshot.board_id).map(snapshotMeta).sort((a,b)=>b.date.localeCompare(a.date)||b.captured_at.localeCompare(a.captured_at));
      return {snapshots,current_snapshot_id:snapshots.find(snapshot=>snapshot.kind==='api')?.id||snapshots[0]?.id,last_read_at:snapshots.find(snapshot=>snapshot.kind==='api')?.captured_at||null,last_status:'historical',last_error:null};
    }
    return null;
  }
  statement(key,value,ignore=false){return this.db.prepare('INSERT '+(ignore?'OR IGNORE ':'')+'INTO ranking_state (key,value) VALUES (?,?)'+(ignore?'':' ON CONFLICT(key) DO UPDATE SET value=excluded.value')).bind(key,JSON.stringify(value));}
  async set(key,value){return this.statement(key,value).run();}
  async seed(){
    if(!await this.get('seed:v1')){
    const statements=[];
    for(const board of BOARDS){
      const snapshots=initial.snapshots.filter(s=>s.board_id===board.id),metas=[];
      for(const snapshot of snapshots){metas.push(snapshotMeta(snapshot));statements.push(this.statement('snapshot:'+snapshot.id,snapshot,true));}
      metas.sort((a,b)=>b.date.localeCompare(a.date)||b.captured_at.localeCompare(a.captured_at));
      statements.push(this.statement('meta:'+board.id,{snapshots:metas,current_snapshot_id:metas.find(s=>s.kind==='api')?.id||metas[0]?.id,last_read_at:metas.find(s=>s.kind==='api')?.captured_at||null,last_status:'initial',last_error:null},true));
    }
    statements.push(this.statement('plan',{status:'pending',timezone:'Asia/Shanghai',time:'13:10',automation_id:null},true));
    statements.push(this.statement('seed:v1',{ready:true},true));await this.db.batch(statements);
    }
    const linkSeed='seed:links:'+verifiedLinks.length;
    if(!await this.get(linkSeed)){
      const statements=[];
      for(const link of verifiedLinks){const board=BOARDS.find(b=>b.id===link.board_id),s=initial.snapshots.find(s=>s.board_id===link.board_id&&s.source_kind==='api'),row=s?.rows.find(r=>r.id===link.work_id);if(!board||!row)throw new Error('观看入口初始映射不匹配');statements.push(this.statement('link:'+board.id+':'+row.id,validateEntry(board,row,link),true));}
      statements.push(this.statement(linkSeed,{ready:true,count:verifiedLinks.length},true));await this.db.batch(statements);
    }
  }
  async withLinks(snapshot){
    if(!snapshot)throw new Error('历史档案缺少所选快照，未使用初始记录补齐');
    const bundled=await this.usesBundledArchive(),keys=snapshot.rows.map(r=>'link:'+snapshot.board_id+':'+r.id),result=bundled?{results:[]}:await this.db.prepare('SELECT key,value FROM ranking_state WHERE key IN ('+keys.map(()=>'?').join(',')+')').bind(...keys).all();
    const links=new Map(result.results.map(r=>[r.key,JSON.parse(r.value)]));
    const board=BOARDS.find(b=>b.id===snapshot.board_id);
    if(bundled)for(const row of snapshot.rows){const key='link:'+board.id+':'+row.id,bundledLink=verifiedLinks.find(link=>link.board_id===board.id&&link.work_id===row.id&&link.original_title===row.original_title&&link.language===row.language);if(bundledLink)links.set(key,{...validateEntry(board,row,bundledLink),verified_at:null});}
    return {...snapshot,rows:snapshot.rows.map(row=>{const link=links.get('link:'+snapshot.board_id+':'+row.id),matches=link&&link.original_title===row.original_title&&link.language===row.language,fallback=nativeEntryUrl(board,row.entry_url);return {...row,entry_url:matches?link.url:fallback,entry_kind:matches?link.kind:fallback?(snapshot.board_id==='tiktok-play'?'platform_clip':'platform_episode'):null,entry_evidence:matches?link.evidence_url:fallback?snapshot.source_api:null,entry_verified_at:matches?link.verified_at:null};})};
  }
  async linkTodos(){
    const todos=[];
    for(const board of BOARDS){const meta=await this.get('meta:'+board.id),id=meta.current_snapshot_id||meta.snapshots.find(s=>s.kind==='api')?.id;if(!id)continue;const s=await this.withLinks(await this.get('snapshot:'+id));if(s.source_kind!=='api')continue;for(const r of s.rows.filter(r=>!r.entry_url)){todos.push({board_id:board.id,work_id:r.id,title_zh:r.title_zh,original_title:r.original_title,language:r.language,episodes:r.episodes});}}
    return todos;
  }
  async recent(at,boardId=null){
    const from=new Date(at-3600000).toISOString(),to=new Date(at).toISOString();
    const rows=(await this.db.prepare('SELECT value FROM ranking_state WHERE key>=? AND key<=? ORDER BY key DESC LIMIT 2000').bind('run:'+from,'run:'+to+'\uffff').all()).results;
    const runs=rows.map(row=>JSON.parse(row.value)).filter(row=>!boardId||row.board_id===boardId);
    return {window_start:from,window_end:to,reads:runs.filter(r=>r.status==='success').length,failures:runs.filter(r=>r.status==='failed').length,changed:runs.reduce((n,r)=>n+(r.changed_count||0),0),new_in_board:runs.reduce((n,r)=>n+(r.new_in_board||0),0),left_board:runs.reduce((n,r)=>n+(r.left_board||0),0),hourly_supported:false,hourly_reason:HOUR_REASON,hourly_play_count:null,hourly_collection_count:null,runs:runs.slice(0,30)};
  }
}
export function compareObserved(previous,current){
  if(!previous||previous.board_date!==current.board_date)return {changed_count:0,new_in_board:0,left_board:0,new_period:true};
  const old=new Map(previous.rows.map(r=>[r.id,r]));let changed_count=0,new_in_board=0;
  for(const row of current.rows){const before=old.get(row.id);if(!before)new_in_board++;else if(before.rank!==row.rank||before.delta.value!==row.delta.value||before.total.value!==row.total.value)changed_count++;}
  const currentIds=new Set(current.rows.map(r=>r.id));
  return {changed_count,new_in_board,left_board:previous.rows.filter(r=>!currentIds.has(r.id)).length,new_period:false};
}
export function validateRevision(previous,current){
  if(!previous||previous.board_date!==current.board_date)return;
  if(current.rows.length<previous.rows.length)throw new Error('来源公开记录减少，等待核对；保留旧榜');
  const old=new Map(previous.rows.map(r=>[r.id,r]));
  if(current.rows.some(r=>{const before=old.get(r.id);return before&&(r.total.value<before.total.value||r.delta.value<before.delta.value);})){throw new Error('来源数值回退，等待核对；保留旧榜');}
}
async function updateBoard(store,board,date,mode,options={}){
  const clock=options.clock||(()=>Date.now()),at=clock(),token=crypto.randomUUID(),key='lock:'+board.id;
  const claim=await store.db.prepare("INSERT INTO ranking_state (key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value WHERE json_extract(ranking_state.value,'$.until')<=?").bind(key,JSON.stringify({token,until:at+90000}),at).run();
  if(claim.meta?.changes===0)return response({detail:'正在更新或刚刚读取过，请稍后再试',retry_after:20},429,{'Retry-After':'20'});
  try{
    const meta=await store.get('meta:'+board.id),currentId=meta.current_snapshot_id||meta.snapshots[0]?.id,current=currentId?await store.get('snapshot:'+currentId):null;
    const beforeMeta=meta.snapshots.find(s=>s.kind==='api'&&s.date===date),before=current?.source_kind==='api'&&current.board_date===date?current:beforeMeta?await store.get('snapshot:'+beforeMeta.id):null;
    const fresh=await fetchPublicBoard(board,date,options);fresh.captured_at=new Date(clock()).toISOString();
    validateRevision(before,fresh);
    const fingerprint=await digest({board_id:fresh.board_id,date:fresh.board_date,kind:fresh.source_kind,rows:fresh.rows});
    fresh.id=board.id+':'+date+':api:'+fingerprint.slice(0,20);
    const existing=await store.get('snapshot:'+fresh.id),observed=compareObserved(before,fresh),completed_at=new Date(clock()).toISOString();
    const run={id:token,board_id:board.id,status:'success',mode,completed_at,date,record_count:fresh.rows.length,links:fresh.rows.filter(r=>r.entry_url).length,...observed,unchanged:before?.id===fresh.id,reused_snapshot:!!existing,snapshot_id:fresh.id};
    const metas=existing?meta.snapshots:[snapshotMeta(fresh),...meta.snapshots];
    metas.sort((a,b)=>b.date.localeCompare(a.date)||b.captured_at.localeCompare(a.captured_at));
    const current_snapshot_id=!current||date>=current.board_date?fresh.id:current.id;
    await store.db.batch([store.statement('snapshot:'+fresh.id,fresh,true),store.statement('meta:'+board.id,{...meta,snapshots:metas,current_snapshot_id,last_read_at:completed_at,last_status:'success',last_error:null}),store.statement('run:'+completed_at+':'+board.id+':'+token,run)]);
    return response({ok:true,run,snapshot:existing||fresh});
  }catch(error){
    const rawMessage=String(error.message||'来源暂时不可用').slice(0,250);
    console.error('Public ranking read failed:',rawMessage);
    const message=error.name==='AbortError'?'来源读取超时，已保留旧榜':/^(来源|公开|作品|累计)/.test(rawMessage)?rawMessage:'来源暂时无法读取，已保留旧榜',completed_at=new Date(clock()).toISOString(),meta=await store.get('meta:'+board.id);
    await store.db.batch([store.statement('meta:'+board.id,{...meta,last_attempt_at:completed_at,last_status:'failed',last_error:message}),store.statement('run:'+completed_at+':'+board.id+':'+token,{id:token,board_id:board.id,status:'failed',mode,completed_at,date,error:message})]);
    return response({detail:message,previous_snapshot_retained:true},502);
  }finally{
    await store.db.prepare("UPDATE ranking_state SET value=? WHERE key=? AND json_extract(value,'$.token')=?").bind(JSON.stringify({token,until:clock()+20000}),key,token).run();
  }
}
export async function handleRankingRequest(request,binding,options={}){
  try{
    const url=new URL(request.url),path=url.pathname,store=new Store(binding,{readOnly:request.method!=='POST'});
    const at=options.clock?options.clock():Date.now(),date=url.searchParams.get('date')||localDate(new Date(at));
    if(request.method==='POST'){
      if(!await authorizedWriter(request,options.access))return response({detail:'只有站长或授权的每日任务可以更新榜单'},403);
      const origin=request.headers.get('Origin');
      if(request.headers.get('Sec-Fetch-Site')==='cross-site'||origin&&origin!==url.origin)return response({detail:'请通过本站或授权的日更任务操作'},403);
      const raw=await request.text();if(raw.length>4000)return response({detail:'请求过大'},413);
      let input;try{input=JSON.parse(raw);}catch{return response({detail:'提交内容无效'},400);}
      await store.seed();
      if(path==='/api/plan'){
        if(Object.keys(input).some(k=>!['status','automation_id'].includes(k))||!['active','paused'].includes(input.status)||typeof input.automation_id!=='string'||input.automation_id.length>250)return response({detail:'日更计划登记无效'},400);
        await store.set('plan',{status:input.status,automation_id:input.automation_id,time:'13:10',timezone:'Asia/Shanghai'});
        return response({ok:true,plan:await store.get('plan')});
      }
      if(path==='/api/links'){
        if(Object.keys(input).some(k=>!['board_id','work_id','original_title','language','url','kind','evidence_url','verified_title'].includes(k)))return response({detail:'观看入口提交字段无效'},400);
        const board=BOARDS.find(b=>b.id===input.board_id);if(!board)return response({detail:'榜单不存在'},400);
        const meta=await store.get('meta:'+board.id),s=await store.get('snapshot:'+(meta.current_snapshot_id||meta.snapshots[0]?.id)),row=s?.source_kind==='api'?s.rows.find(r=>r.id===input.work_id):null;
        if(!row)return response({detail:'作品已不在当前公开榜，请重新核对'},409);
        let entry;try{entry=validateEntry(board,row,input);}catch(error){return response({detail:error.message},400);}
        await store.set('link:'+board.id+':'+row.id,entry);return response({ok:true,entry});
      }
      if(path!=='/api/update')return response({detail:'接口不存在'},404);
      if(Object.keys(input).some(k=>!['board_id','date','mode'].includes(k)))return response({detail:'只接受榜单、日期和读取方式'},400);
      const board=BOARDS.find(b=>b.id===input.board_id),target=input.date||date,mode=input.mode||'manual';
      if(!board||!validDate(target)||target>localDate(new Date(at))||!['manual','scheduled'].includes(mode))return response({detail:'榜单、日期或读取方式无效'},400);
      if(mode==='scheduled'&&(await store.get('plan')).status!=='active')return response({detail:'此站日更计划未启用'},409);
      return updateBoard(store,board,target,mode,options);
    }
    if(path==='/api/boards'){
      const metas=await Promise.all(BOARDS.map(b=>store.get('meta:'+b.id)));
      return response({boards:BOARDS.map((b,i)=>({...b,...metas[i]})),plan:await store.get('plan'),recent:await store.recent(at),today:localDate(new Date(at)),can_update:await authorizedWriter(request,options.access),initial_history_count:160,source_update_time:'12:00',free_limit:5});
    }
    if(path==='/api/board'){
      const board=BOARDS.find(b=>b.id===url.searchParams.get('board_id'));if(!board)return response({detail:'榜单不存在'},404);
      const meta=await store.get('meta:'+board.id),preferred=url.searchParams.get('view')==='top20'?meta.snapshots.find(s=>s.count===20)?.id:null,id=url.searchParams.get('snapshot')||preferred||meta.current_snapshot_id||meta.snapshots[0]?.id;
      if(!id||!meta.snapshots.some(s=>s.id===id))return response({detail:'没有这一版榜单'},404);
      return response({board,snapshot:await store.withLinks(await store.get('snapshot:'+id)),meta,recent:await store.recent(at,board.id),today:localDate(new Date(at))});
    }
    if(path==='/api/update'){
      return response({plan:await store.get('plan'),boards:BOARDS.map(b=>({id:b.id,name:b.name,metric:b.metric,source:sourceUrl(b,date)})),date,links_to_verify:await store.linkTodos(),contract:{method:'POST',fields:['board_id','date','mode'],scheduled_mode:'scheduled',one_board_per_request:true,free_limit:5,service_header:'X-Ranking-Service-Authorization',link_writer:'/api/links',link_fields:['board_id','work_id','original_title','language','url','kind','evidence_url','verified_title'],link_kinds:['platform_episode','platform_clip','official_clip'],instructions:'仅更新本独立站八个公开日榜，逐榜读取第一页前5条并回读。用当次Sites元数据凭据，服务头与平台访问头仅发本站。缺少直达的新增作品核官方页和语言后补链接，片段不冒充全剧；失败保旧，不买会员、不分页、不改旧雷达，不把日榜作为小时量。'},recent:await store.recent(at)});
    }
    return response({detail:'接口不存在'},404);
  }catch(error){console.error('Ranking request:',error.message);return response({detail:'榜单服务暂时不可用，请稍后重试'},503);}
}

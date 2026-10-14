// Independent first-party adapters. No analytics-site endpoint or browser login.
import {SOURCES} from './source-registry.mjs';
import {collectPlatformCatalog,verifyPlatformEntry} from './platform-adapters.mjs';
export {SOURCES};
const MAX_BYTES=5000000;
const unescapeText=value=>String(value||'').replace(/&#(?:x([a-f0-9]+)|(\d+));/gi,(_,hex,num)=>String.fromCodePoint(parseInt(hex||num,hex?16:10))).replaceAll('&amp;','&').replaceAll('&quot;','"').replaceAll('&apos;',"'").replaceAll('&lt;','<').replaceAll('&gt;','>');
const clean=value=>unescapeText(value).replace(/<[^>]*>/g,'').replace(/\s+/g,' ').trim();
export const titleIdentity=value=>clean(value).normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
const counter=value=>Number.isSafeInteger(value)&&value>=0?value:null;
export const identity=row=>row.platform+':'+row.language+':'+row.work_id;
export function extractNextData(html){
 if(typeof html!=='string')throw new Error('官网文档无效');
 const match=html.match(/<script[^>]*\bid=["']__NEXT_DATA__["'][^>]*>([\s\S]*?)<\/script>/i);
 if(!match)throw new Error('官网公开目录结构已改变');
 let next;try{next=JSON.parse(match[1]);}catch{throw new Error('官网目录数据不完整');}
 return next;
}
export function canonicalReelEpisode(value,expectedId=null){
 try{
  const url=new URL(value,'https://www.reelshort.com/');
  if(url.protocol!=='https:'||url.username||url.password||url.port||!['www.reelshort.com','reelshort.com'].includes(url.hostname))return null;
  let path=url.pathname.replace(/^\/episodes\/%2[fF]episodes%2[fF]/,'/episodes/');
  const match=path.match(/^\/episodes\/episode-(\d+)-[^/]+-([a-f0-9]{24})-([a-z0-9]{1,32})\/?$/i);
  if(!match||Number(match[1])!==1||expectedId&&match[2].toLowerCase()!==expectedId.toLowerCase())return null;
  url.hostname='www.reelshort.com';url.pathname=path;url.search='';url.hash='';
  return url.href;
 }catch{return null;}
}
function derivedEpisode(book){
 const id=String(book.book_id||''),chapter=String(book.chapter_id||book.start_play?.chapter_id||'');
 if(!/^[a-f0-9]{24}$/i.test(id)||!/^[a-z0-9]{1,32}$/i.test(chapter))return null;
 const slug=String(book.book_title||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
 if(!slug)return null;
 return canonicalReelEpisode('/episodes/episode-1-'+slug+'-'+id+'-'+chapter,id);
}
export function canonicalReelWork(value,expectedId){
 try{const url=new URL(value,'https://www.reelshort.com/');if(url.protocol!=='https:'||url.username||url.password||url.port||!['www.reelshort.com','reelshort.com'].includes(url.hostname))return null;const match=url.pathname.match(/^\/movie\/[^/]+-([a-f0-9]{24})\/?$/i);if(!match||match[1].toLowerCase()!==expectedId.toLowerCase())return null;url.hostname='www.reelshort.com';url.search='';url.hash='';return url.href;}catch{return null;}
}
function derivedWork(book){const slug=String(book.book_title||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');return slug?canonicalReelWork('/movie/'+slug+'-'+book.book_id,String(book.book_id)):null;}
export function parseReelshortCatalog(html){
 const next=extractNextData(html),web=next.props?.pageProps?.fallback?.['/api/ms/hall/webInfo'];
 if(!web||!Array.isArray(web.bookShelfList)||!web.bookShelfList.length)throw new Error('官网书架未完整返回');
 const anchors=[...html.matchAll(/<a\b[^>]*\bhref=["']([^"']+)["']/gi)].map(match=>unescapeText(match[1]));
 const linkById=new Map();
 for(const href of anchors){const url=canonicalReelEpisode(href);if(url){const id=new URL(url).pathname.match(/-([a-f0-9]{24})-[a-z0-9]{1,32}$/i)?.[1].toLowerCase();if(id&&!linkById.has(id))linkById.set(id,url);}}
 const works=new Map(),sections=[];let invalid=0;
 for(const shelf of web.bookShelfList){
  if(!shelf||typeof shelf!=='object')throw new Error('官网书架格式改变');
  if(!('books' in shelf)){
   if(shelf.type!==5002||shelf.ui_style!==5003||shelf.bookshelf_name)throw new Error('官网书架条目缺失，保留成功版');
   continue; // The one observed render-only widget type; new structures require review.
  }
  if(!Array.isArray(shelf.books))throw new Error('官网书架缺页');
  const name=clean(shelf.bookshelf_name||'未命名书架').slice(0,120);
  sections.push({name,count:shelf.books.length});
  for(let position=0;position<shelf.books.length;position++){
   const book=shelf.books[position],work_id=String(book?.book_id||'').toLowerCase(),language=String(book?.lang||'').trim(),title=clean(book?.book_title).slice(0,500);
   if(!/^[a-f0-9]{24}$/.test(work_id)||!language||language.length>24||!title||counter(book.read_count)===null){invalid++;continue;}
   const id='reelshort:'+language+':'+work_id,previous=works.get(id),observedHref=linkById.get(work_id);
   if(previous&&previous.counter.value!==book.read_count)throw new Error('同一作品官网计数冲突，等待核对');
   const tags=(Array.isArray(book.theme_list)?book.theme_list.map(t=>clean(t.tag_name)):Array.isArray(book.theme)?book.theme:[]).filter(t=>typeof t==='string'&&t).slice(0,8);
   const row=previous||{id,platform:'reelshort',work_id,language,original_title:title,episodes:counter(book.chapter_count),tags,counter:{field:'read_count',value:book.read_count,precision:'public_integer',semantic_version:'reelshort.read_count.public-v1',scope:'source_public_counter'},collection:{field:'collect_count',value:counter(book.collect_count),precision:'public_integer',semantic_version:'reelshort.collect_count.public-v1'},source_url:'https://www.reelshort.com/',candidate_url:observedHref||derivedEpisode(book),candidate_method:observedHref?'official_href':'source_identity_route_to_verify',native_positions:[]};
   row.book_type=counter(book.book_type);row.content_kind=book.book_type===2&&tags.includes('Interactive')?'interactive':'series';row.work_candidate_url=derivedWork(book);row.synopsis=clean(book.special_desc).slice(0,2200);row.evidence_scope='catalog_excerpt';
   row.native_positions.push({section:name,position:position+1});works.set(id,row);
  }
 }
 const rows=[...works.values()];
 if(!sections.length||rows.length<20||invalid>Math.max(2,rows.length*.05))throw new Error('官网有效候选不足或解析不完整，保留成功版');
 return {platform:'reelshort',language:'en',source_url:'https://www.reelshort.com/',source_kind:'official_catalog',rows,coverage:{kind:'homepage_shelves',label:'官网公开书架',candidate_count:rows.length,section_count:sections.length,sections,invalid_rows:invalid,read_complete:true,platform_catalogue_complete:false},metric:{field:'read_count',label:'公开累计量',semantic_version:'reelshort.read_count.public-v1',precision:'public_integer',meaning:'官网公开字段；不宣称全网播放量或观看人数'}};
}
export const REEL_TOP_SHELF='https://www.reelshort.com/shelf/top-short-movies-dramas-51003506';
export function parseReelshortShelf(html){
 const p=extractNextData(html).props?.pageProps;
 if(String(p?.shelfId)!=='51003506'||p.locale!=='en'||p.page!==1||!Array.isArray(p.list)||p.list.length!==p.total||p.list.length<20||p.list.length>2000)throw new Error('TOP公开书架身份或完整JSON集合已改变');
 const anchors=[...html.matchAll(/<a\b[^>]*\bhref=["']([^"']+)["']/gi)].map(m=>unescapeText(m[1])),dom=[...new Set(anchors.map(h=>{try{return new URL(h,REEL_TOP_SHELF).pathname.match(/^\/movie\/[^/]+-([a-f0-9]{24})\/?$/)?.[1];}catch{return null;}}).filter(Boolean))];
 if(dom.length!==Math.min(12,p.list.length)||dom.some((id,i)=>id!==String(p.list[i]?.book_id)))throw new Error('TOP书架JSON与当前页可见作品顺序不符');
 const rows=p.list.map((b,i)=>{const work_id=String(b.book_id||'').toLowerCase(),language=String(b.lang||''),original_title=clean(b.book_title),tags=(Array.isArray(b.theme_list)?b.theme_list.map(t=>clean(t.tag_name)):b.theme||[]).filter(Boolean).slice(0,8);
  if(!/^[a-f0-9]{24}$/.test(work_id)||language!=='en'||!original_title||counter(b.read_count)===null)throw new Error('TOP书架身份或整数不完整');
  const row={id:'reelshort:'+language+':'+work_id,platform:'reelshort',work_id,language,original_title,episodes:counter(b.chapter_count),tags,book_type:counter(b.book_type),content_kind:b.book_type===2&&tags.includes('Interactive')?'interactive':'series',counter:{field:'read_count',value:b.read_count,precision:'public_integer',semantic_version:'reelshort.read_count.top-shelf-v2',scope:'official_top_shelf_public_json'},collection:{field:'collect_count',value:counter(b.collect_count),precision:'public_integer',semantic_version:'reelshort.collect_count.public-v1'},synopsis:clean(b.special_desc).slice(0,2200),evidence_scope:'catalog_excerpt',source_url:REEL_TOP_SHELF,candidate_url:derivedEpisode(b),candidate_method:'source_identity_route_to_verify',work_candidate_url:derivedWork(b),native_positions:[{section:'TOP公开JSON书架',position:i+1}]};return row;
 });if(new Set(rows.map(r=>r.id)).size!==rows.length)throw new Error('TOP书架重复身份');
 return {rows,coverage:{json_candidates:rows.length,dom_visible_current_page:dom.length,ui_pages_declared:p.totalPage,primary_path:'__NEXT_DATA__.props.pageProps.list',dom_order_checked:true}};
}
export function mergeReelshortCatalog(home,top,homeAt,topAt){
 const map=new Map(top.rows.map(row=>[row.id,{...row,rank_eligible:true,source_read_at:topAt}]));
 for(const row of home.rows){const preferred=map.get(row.id);if(preferred){preferred.native_positions.push(...row.native_positions);preferred.alternate_source_displays=[{source_url:row.source_url,field:'read_count',value:row.counter.value,source_read_at:homeAt,priority:'top_shelf_before_homepage'}];if(!preferred.candidate_url&&row.candidate_url){preferred.candidate_url=row.candidate_url;preferred.candidate_method=row.candidate_method;}}else map.set(row.id,{...row,rank_eligible:false,source_read_at:homeAt});}
 return {...home,rows:[...map.values()],coverage:{...home.coverage,...top.coverage,label:'TOP书架公开JSON候选；首页额外作品仅发现',candidate_count:map.size,rankable_candidates:top.rows.length,homepage_only_discovery:map.size-top.rows.length,homepage_candidates:home.rows.length,source_priority:'TOP书架单一计数范围自排，首页仅补发现与备选证据，不混排',pages_read:2,platform_catalogue_complete:false},metric:{...home.metric,semantic_version:'reelshort.top-shelf-ranking-v2',meaning:'仅在TOP书架公开JSON集合内按read_count自排；首页额外作品只进发现池，新TOP口径禁止与旧首页口径算增量。'}};
}
function assertOfficialUrl(value){
 const url=new URL(value);
 if(url.protocol!=='https:'||url.username||url.password||url.port||!SOURCES.filter(s=>s.enabled).some(s=>s.hosts.includes(url.hostname)))throw new Error('只读取已接入平台官网');
 return url.href;
}
export async function readOfficialRecord(value,{fetcher=fetch,timeout=10000,clock=Date.now}={}){
 const url=assertOfficialUrl(value),request_started_at=new Date(clock()).toISOString(),controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeout);
 try{
  const response=await fetcher(url,{redirect:'manual',headers:{Accept:'text/html,application/xhtml+xml','Accept-Language':'en-US,en;q=0.8'},signal:controller.signal});
  const response_headers_received_at=new Date(clock()).toISOString();
  if(response.status!==200){const error=new Error('官网读取失败（HTTP '+response.status+'）');error.http_status=response.status;error.retry_after=response.headers.get('retry-after');await response.body?.cancel().catch(()=>{});throw error;}
  const reader=response.body.getReader(),chunks=[];let size=0;
  while(true){const chunk=await reader.read();if(chunk.done)break;size+=chunk.value.byteLength;if(size>MAX_BYTES){await reader.cancel();throw new Error('官网文档超过采集上限');}chunks.push(chunk.value);}
  const bytes=new Uint8Array(size);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}
  const response_completed_at=new Date(clock()).toISOString(),response_sha256=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(v=>v.toString(16).padStart(2,'0')).join('');
  return {html:new TextDecoder().decode(bytes),trace:{source_url:url,request_started_at,response_headers_received_at,response_completed_at,response_sha256,http_date:response.headers.get('date'),statistics_updated_at:null,bytes:size}};
 }finally{clearTimeout(timer);}
}
export async function readOfficialDocument(value,options={}){return (await readOfficialRecord(value,options)).html;}
export async function collectOfficialCatalog(platform,options={}){
 if(platform!=='reelshort'){
  if(SOURCES.find(s=>s.id===platform)?.durable_catalog)return collectPlatformCatalog(platform,options);
  const clock=options.clock||Date.now,start=clock();
  for(let attempt=0;attempt<2;attempt++){try{return await collectPlatformCatalog(platform,{...options,catalogBudgetMs:options.catalogBudgetMs?Math.max(1000,options.catalogBudgetMs-(clock()-start)):undefined});}catch(error){if(attempt===1||error.catalog_checkpoint||!(error.name==='AbortError'||/HTTP (502|503|504)/.test(error.message))||options.catalogBudgetMs&&clock()-start+9000>options.catalogBudgetMs)throw error;}}
 }
 for(let attempt=0;attempt<2;attempt++){
  try{const clock=options.clock||Date.now,html=await readOfficialDocument('https://www.reelshort.com/',{...options,timeout:8000}),home=parseReelshortCatalog(html),homeAt=new Date(clock()).toISOString();if(![...html.matchAll(/<a\b[^>]*\bhref=["']([^"']+)["']/gi)].some(m=>{try{return new URL(unescapeText(m[1]),'https://www.reelshort.com/').href===REEL_TOP_SHELF;}catch{return false;}}))throw new Error('首页尚未提供已核实TOP书架入口');const top=parseReelshortShelf(await readOfficialDocument(REEL_TOP_SHELF,{...options,timeout:8000}));return mergeReelshortCatalog(home,top,homeAt,new Date(clock()).toISOString());}
  catch(error){if(attempt===1||!(error.name==='AbortError'||/HTTP (502|503|504)/.test(error.message)))throw error;}
 }
}
export async function verifyOfficialEntry(row,options={}){
 if(row.platform!=='reelshort')return verifyPlatformEntry(row,options);
 const interactive=row.content_kind==='interactive',url=interactive?canonicalReelWork(row.work_candidate_url,row.work_id):canonicalReelEpisode(row.candidate_url,row.work_id);
 if(!url)return {work_id:row.work_id,language:row.language,status:'pending',url:null,reason:'官网尚未提供可核实的第一集地址'};
 try{
  const html=await readOfficialDocument(url,{...options,timeout:Math.min(options.timeout||8000,8000)});
  const heading=clean(html.match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/i)?.[1]),pageTitle=clean(html.match(/<title>([^<]+)<\/title>/i)?.[1]);
  const display=heading||pageTitle,next=extractNextData(html).props?.pageProps,data=next?.data;
  const expected=titleIdentity(row.original_title);
  if(data?.book_id!==row.work_id||data?.lang!==row.language||titleIdentity(data?.book_title)!==expected||!titleIdentity(display).includes(expected)||next.web_prohibit!==0)throw new Error('官方页面与作品身份、语种或区域开放状态不符');
  let availability='platform',chapter_scope=null;
  if(interactive){
   if(data.book_type!==2||!row.tags.includes('Interactive'))throw new Error('互动作品类型待核对');
   const hrefs=[...html.matchAll(/href=["']([^"']+)["']/gi)].map(m=>unescapeText(m[1]));
   const full=hrefs.find(h=>{try{const u=new URL(h,url);return ['www.reelshort.com','reelshort.com'].includes(u.hostname)&&new RegExp('^/full-episodes/[^/]+-'+row.work_id+'$').test(u.pathname);}catch{return false;}});
   if(!full)throw new Error('互动作品的公开章节范围待核对');
   const fullUrl=new URL(full,url).href,episodeHtml=await readOfficialDocument(fullUrl,{...options,timeout:3500}),episodeData=extractNextData(episodeHtml).props?.pageProps?.data;
   if(episodeData?.book_id!==row.work_id||episodeData.lang!==row.language||titleIdentity(episodeData.book_title)!==expected||!Array.isArray(episodeData.chapter_list)||!episodeData.chapter_list.length)throw new Error('公开章节身份待核对');
   const total=counter(episodeData.total),pageCount=counter(episodeData.totalPage)??(counter(episodeData.page_size)&&total!==null?Math.ceil(total/episodeData.page_size):null);
   const complete=total===episodeData.chapter_list.length&&pageCount===1;
   chapter_scope={source_url:fullUrl,total,returned:episodeData.chapter_list.length,page_count:pageCount,complete};
   availability=complete&&episodeData.chapter_list.every(c=>c.serial_number===0)?'trailer_on_web':complete?'platform':'public_scope_pending';
  }
  else if(!/episode\s*1\b/i.test(display)||data.serial_number!==1||data.chapter_id!==new URL(url).pathname.split('-').at(-1))throw new Error('第一集章节身份不符');
  return {work_id:row.work_id,platform:row.platform,language:row.language,original_title:row.original_title,url,status:'verified',kind:interactive?'platform_work':'platform_episode',availability,chapter_scope,verification_version:'official-entry-v2',evidence_url:url,evidence_title:display,method:interactive?'official_movie_route_identity_checked':row.candidate_method,checked_at:new Date().toISOString(),playback_verified:false};
 }catch(error){return {work_id:row.work_id,platform:row.platform,language:row.language,original_title:row.original_title,status:'pending',url:null,reason:error.name==='AbortError'?'官方页面核对超时':String(error.message).slice(0,160),checked_at:new Date().toISOString(),playback_verified:false};}
}
export function formatOwnedCount(value){
 if(value===null||value===undefined)return '—';
 if(value>=1e8)return (value/1e8).toFixed(2)+'亿';
 if(value>=1e4)return (value/1e4).toFixed(2)+'万';
 return value.toLocaleString('zh-CN');
}

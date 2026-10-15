import {sourceById,entryVersion} from './source-registry.mjs';
import {readOfficialDocument,extractNextData,titleIdentity,identity} from './source-adapters.mjs';
import {initialState,flightData,findObjects,hrefs,text,safeInteger,displayedCounter} from './public-page-data.mjs';
import {collectShortmaxCatalog,readShortmaxWork} from './shortmax-adapter.mjs';
import {collectDurableCatalog} from './durable-catalog.mjs';
import {collectGoodshortApiCatalog} from './goodshort-api-catalog.mjs';
import {readGoodshortApiPage} from './goodshort-api-reader.mjs';
import {collectSceneweaverCatalog,verifySceneweaverEntry} from './sceneweaver-adapter.mjs';
export const languageCode=value=>({ENGLISH:'en',SPANISH:'es',PORTUGUESE:'pt',THAI:'th',INDONESIAN:'id',JAPANESE:'ja',VIETNAMESE:'vi',CHINESE:'zh',KOREAN:'ko',GERMAN:'de',FRENCH:'fr'}[value]||(/^[a-z]{2}(?:[_-][A-Z]{2})?$/.test(value||'')?value.split(/[_-]/)[0]:null));
export function officialUrl(platform,value,kind,workId){
 try{const source=sourceById(platform),u=new URL(value,source.url);if(u.protocol!=='https:'||u.username||u.password||u.port||!source.hosts.includes(u.hostname))return null;
  const id=String(workId),escaped=id.replace(/[^0-9a-z]/gi,'');if(!id||escaped!==id)return null;
  const valid=platform==='goodshort'?(kind==='episode'?new RegExp('^/episode/[^/]+-'+id+'/0*1-\\d+/?$'):new RegExp('^/drama/[^/]+-'+id+'/?$')):platform==='dramabox'?(kind==='episode'?new RegExp('^/video/'+id+'_[^/]+/\\d+_Episode-1/?$','i'):new RegExp('^/drama/'+id+'/[^/]+/?$')):platform==='netshort'?new RegExp('^/episode/[^/]+-'+id+'/?$'):platform==='shortmax'?(kind==='episode'?new RegExp('^/episode/[^/]+-'+id+'-1/?$'):new RegExp('^/drama/[^/]+-'+id+'/?$')):null;
  if(!valid?.test(u.pathname))return null;u.hostname=new URL(source.url).hostname;u.search='';u.hash='';return u.href;
 }catch{return null;}
}
function tagsOf(book){const tags=Array.isArray(book.tagsList)?book.tagsList.map(t=>text(t.name)):Array.isArray(book.labelList)?book.labelList.map(t=>text(t.labelName)):Array.isArray(book.tags)?book.tags:book.labels;return (Array.isArray(tags)?tags:[]).map(text).filter(Boolean).slice(0,8);}
function displayedRow(platform,book,source_url,position,anchors){
 const work_id=String(book.bookId||''),language=languageCode(book.language)||(/英文|英语/.test((book.typeOneNames||[]).join(' '))?'en':null),original_title=text(book.bookName),display=displayedCounter(book.viewCountDisplay);
 if(!/^\d{5,24}$/.test(work_id)||!language||!original_title||!display)return null;
 const candidate_url=anchors.map(a=>officialUrl(platform,a,'work',work_id)).find(Boolean);if(!candidate_url)return null;
 const row={platform,work_id,language,original_title,episodes:safeInteger(book.chapterCount),tags:tagsOf(book),content_kind:'series',source_url,candidate_url,candidate_method:'official_href',native_positions:[{section:source_url,position}],native_rank:position,
  counter:{...display,field:'viewCountDisplay',semantic_version:platform+'.viewCountDisplay.rounded-v1',scope:'official_public_display'},collection:{field:'unverified',value:null,precision:'unknown'},
  source_fields:{viewCount:safeInteger(book.viewCount),followCount:safeInteger(book.followCount),viewCountDisplay:text(book.viewCountDisplay),note:'未核实原始整数字段与展示量的换算；不用于增量计算'},
  synopsis:text(book.introduction).slice(0,2200)};row.id=identity(row);return row;
}
function complete(platform,rows,coverage,metric){if(rows.length<20)throw new Error('官网有效作品不足20条，保留上次成功榜');return {platform,language:'en-page',source_kind:'official_catalog',source_url:sourceById(platform).url,rows,coverage:{...coverage,candidate_count:rows.length,read_complete:true,platform_catalogue_complete:false},metric};}
const roundedMetric=platform=>({field:'viewCountDisplay',label:'官网展示量（约）',ranking_mode:'counter',precision:'display_rounded',growth_supported:false,semantic_version:platform+'.viewCountDisplay.rounded-v1',meaning:'按官网原始展示量约值排序，并列按作品ID；不将原始字段换算成播放或小时变化。'});
function primaryRows(books,platform,url,anchors){if(!Array.isArray(books)||books.length<10)throw new Error('官网目录缺页');const rows=books.map((b,i)=>displayedRow(platform,b,url,i+1,anchors));if(rows.some(r=>!r))throw new Error('官网目录作品身份或展示量缺失');return rows;}
function mergeRows(arrays){const map=new Map();for(const row of arrays.flat()){const previous=map.get(row.id);if(previous){previous.native_positions.push(...row.native_positions);previous.alternate_source_displays=[...(previous.alternate_source_displays||[]),{source_url:row.source_url,raw_display:row.counter.raw_display,priority:'catalogue_before_homepage'}];}else map.set(row.id,row);}return [...map.values()];}
function withReadClocks(catalog,readTimes){return {...catalog,rows:catalog.rows.map(row=>{const source_read_at=readTimes.get(row.source_url);if(!source_read_at)throw new Error('官方目录字段读取时间缺失');return {...row,source_read_at,alternate_source_displays:row.alternate_source_displays?.map(display=>({...display,source_read_at:readTimes.get(display.source_url)||null}))};})};}
export function parseGoodshortPages(first,second,third=null){
 const firstUrl=sourceById('goodshort').url,secondUrl=firstUrl+'?page=2',one=initialState(first),two=initialState(second);
 if(one.Browse?.popular!=='POPULAR'||two.Browse?.popular!=='POPULAR'||!hrefs(first).some(h=>new URL(h,firstUrl).href===secondUrl))throw new Error('官网热门分页或排序已改变');
 const a=primaryRows(one.Browse.bookList,'goodshort',firstUrl,hrefs(first)),b=primaryRows(two.Browse.bookList,'goodshort',secondUrl,hrefs(second));
 let c=[];if(third){if(!hrefs(second).some(h=>new URL(h,secondUrl).href===firstUrl+'?page=3'))throw new Error('官网第二页未公开第三页入口');const data=initialState(third);if(data.Browse?.popular!=='POPULAR')throw new Error('第三页热门排序改变');c=primaryRows(data.Browse.bookList,'goodshort',firstUrl+'?page=3',hrefs(third));if(c.every(r=>[...a,...b].some(old=>old.id===r.id)))throw new Error('第三页没有新的目录身份');}
 return complete('goodshort',mergeRows([a,b,c]),{kind:'popular_catalogue_pages',label:'官网热门目录前'+(third?3:2)+'页',pages_read:third?3:2,total_pages:safeInteger(one.Browse.totalPage),total_declared:safeInteger(one.Browse.total),stop_reason:'本轮已核实的有界目录范围',rank_scope:'本次公开候选范围'},roundedMetric('goodshort'));
}
export function parseDramaboxPages(home,first,second,third=null){
 const p1=extractNextData(first).props?.pageProps,p2=extractNextData(second).props?.pageProps,url='https://www.dramabox.com/browse/0',url2=url+'/2';
 if(p1?.pageNo!==1||p2?.pageNo!==2||p1.locale!=='en'||p2.locale!=='en'||p1.typeTwoId!==0||p2.typeTwoId!==0||!hrefs(first).some(h=>new URL(h,url).href===url2))throw new Error('官网分页身份或语种已改变');
 const a=primaryRows(p1.bookList,'dramabox',url,hrefs(first)),b=primaryRows(p2.bookList,'dramabox',url2,hrefs(second)),h=extractNextData(home).props?.pageProps;
 if(!Array.isArray(h?.bigList)||!Array.isArray(h.smallData)||h.smallData.some(x=>!Array.isArray(x.items)))throw new Error('官网书架缺失');
 const homeBooks=[...h.bigList,...h.smallData.flatMap(s=>s.items)],extra=homeBooks.map((book,i)=>displayedRow('dramabox',book,'https://www.dramabox.com/',i+1,hrefs(home))).filter(Boolean);
 let c=[];if(third){const p3=extractNextData(third).props?.pageProps,url3=url+'/3';if(p3?.pageNo!==3||p3.locale!=='en'||p3.typeTwoId!==0||!hrefs(second).some(h=>new URL(h,url2).href===url3))throw new Error('官网第三页身份或实际入口改变');c=primaryRows(p3.bookList,'dramabox',url3,hrefs(third));if(c.every(r=>[...a,...b].some(old=>old.id===r.id)))throw new Error('第三页没有新的目录身份');}
 return complete('dramabox',mergeRows([a,b,c,extra]),{kind:'homepage_and_catalogue_pages',label:(extra.length?'官网书架及目录前':'官网目录前')+(third?3:2)+'页',pages_read:third?3:2,total_pages:safeInteger(p1.pages),stop_reason:'本轮已核实的有界目录范围',homepage_candidates:extra.length,homepage_discovered:homeBooks.length,homepage_without_verified_language:homeBooks.length-extra.length,rank_scope:'本次公开候选范围'},roundedMetric('dramabox'));
}
async function collectDramaboxCatalog(options={}){
 const clock=options.clock||Date.now,start=clock(),budget=options.catalogBudgetMs||100000,readTimes=new Map(),read=async url=>{const html=await readOfficialDocument(url,{...options,timeout:8000});readTimes.set(url,new Date(clock()).toISOString());return html;},source=sourceById('dramabox');
 let checkpoint=options.catalogCheckpoint;if(checkpoint&&(clock()-Date.parse(checkpoint.started_at)>5*60000||!checkpoint.counter_home_read_at||checkpoint.catalog?.rows?.some(row=>!row.source_read_at)))checkpoint=null;
 if(!checkpoint){const first=await read(source.url);if(!hrefs(first).some(h=>new URL(h,source.url).href===source.url+'/2'))throw new Error('官网没有提供下一页');const [home,second]=await Promise.all([read('https://www.dramabox.com/'),read(source.url+'/2')]),third=hrefs(second).some(h=>new URL(h,source.url+'/2').href===source.url+'/3')?await read(source.url+'/3'):null,catalog=parseDramaboxPages(home,first,second,third),data=extractNextData(home).props.pageProps,anchors=hrefs(home),candidates=new Map();
  for(const b of [...data.bigList,...data.smallData.flatMap(s=>s.items)]){const id=String(b.bookId||''),url=anchors.map(h=>officialUrl('dramabox',h,'work',id)).find(Boolean);if(!url||!text(b.bookName)||!displayedCounter(b.viewCountDisplay))throw new Error('官网首页作品目录身份或量缺失');if(!candidates.has(id))candidates.set(id,{book:b,url});}
  checkpoint={catalog:withReadClocks(catalog,readTimes),counter_home_read_at:readTimes.get('https://www.dramabox.com/'),candidates:[...candidates.values()],rows:[],cursor:0,started_at:new Date(clock()).toISOString()};
 }
 while(checkpoint.cursor<checkpoint.candidates.length){
  if(clock()-start+9000>budget){const e=new Error('首页作品语种分段核对中');e.catalog_checkpoint=checkpoint;throw e;}
  const slice=checkpoint.candidates.slice(checkpoint.cursor,checkpoint.cursor+4),result=await Promise.all(slice.map(async candidate=>{const html=await read(candidate.url),book=extractNextData(html).props?.pageProps?.bookInfo;
   if(String(book?.bookId)!==String(candidate.book.bookId)||titleIdentity(book?.bookName)!==titleIdentity(candidate.book.bookName)||!languageCode(book?.language))throw new Error('官网首页作品详情身份或语种不符');
   const row=displayedRow('dramabox',{...candidate.book,language:book.language},'https://www.dramabox.com/',checkpoint.cursor+slice.indexOf(candidate)+1,[candidate.url]);if(!row)throw new Error('官网首页量或字段缺失');row.source_read_at=checkpoint.counter_home_read_at;row.source_fields.identity_source_url=candidate.url;row.source_fields.identity_read_at=readTimes.get(candidate.url);return row;
  }));checkpoint.rows.push(...result);checkpoint.cursor+=slice.length;
 }
 if(clock()-Date.parse(checkpoint.started_at)>5*60000)throw new Error('首页身份核对跨度超过5分钟，保留成功版');
 const previous=checkpoint.catalog.rows.length,rows=mergeRows([checkpoint.catalog.rows,checkpoint.rows]);return {...checkpoint.catalog,rows,coverage:{...checkpoint.catalog.coverage,label:'官网书架及目录前'+checkpoint.catalog.coverage.pages_read+'页',candidate_count:rows.length,homepage_candidates:checkpoint.rows.length,homepage_new_unique:rows.length-previous,homepage_without_verified_language:0,started_at:checkpoint.started_at,completed_at:new Date(clock()).toISOString(),max_capture_span_seconds:300}};
}
export function parseNetshortHot(html){
 const lists=findObjects(flightData(html),o=>Array.isArray(o.marketingList)&&o.pageNum===1&&o.pageSize===20);if(!lists.length)throw new Error('官网热门主目录缺失，不能用推荐组件替代');
 const primary=lists[0],books=primary.marketingList,domIds=[...new Set(hrefs(html).map(h=>h.match(/^\/hotseries\/[^/]+-(\d{16,24})\/?$/)?.[1]).filter(Boolean))];
 if(books.length!==20||domIds.length!==20||books.some((b,i)=>String(b.shortPlayId)!==domIds[i]))throw new Error('官网热门数据与主目录顺序不符，保留成功版');
 const rows=books.map((b,i)=>{const work_id=String(b.shortPlayId),language=languageCode(b.language),title=text(b.shortPlayNameNoHL||b.shortPlayName),candidate_url=officialUrl('netshort',b.shortPlayNameEpisodeUrl,'episode',work_id);
  if(!/^\d{16,24}$/.test(work_id)||!language||!title||!candidate_url)throw new Error('官网热门作品身份不完整');
  const r={platform:'netshort',work_id,library_id:String(b.shortPlayLibraryId||''),language,original_title:title,episodes:safeInteger(b.totalEpisode),tags:tagsOf(b),synopsis:text(b.shotIntroduce).slice(0,2200),content_kind:'series',counter:{field:'not_published',value:null,precision:'unknown',growth_supported:false,semantic_version:'netshort.hotseries.marketing-order-v2'},collection:{field:'not_published',value:null,precision:'unknown'},native_rank:i+1,native_positions:[{section:'官方热门主目录',position:i+1}],source_url:sourceById('netshort').url,candidate_url,candidate_method:'official_ssr_first_episode_href'};r.id=identity(r);return r;});
 if(new Set(rows.map(r=>r.id)).size!==rows.length)throw new Error('官网热门目录重复作品，保留上次成功版');
 return complete('netshort',rows,{kind:'official_hot_directory',label:'官网热门主目录第一页',pages_read:1,total_declared:safeInteger(primary.totalCount),dom_order_checked:true,rank_scope:'平台热门主目录顺序；非公开播放量排行榜'},{field:'not_published',label:'官方热门目录顺序',ranking_mode:'native',precision:'unknown',growth_supported:false,semantic_version:'netshort.hotseries.marketing-order-v2',meaning:'保留官网热门主目录的作品顺序，已与页面目录核对；平台未公开可验证计数，不推算播放或收藏。'});
}
export async function collectPlatformCatalog(platform,options={}){
 const source=sourceById(platform);if(!source?.enabled)throw new Error(source?.reason||'来源未接入');
 if(platform==='sceneweaver')return collectSceneweaverCatalog(options);
 if(source.public_api_catalog){const catalog=await collectGoodshortApiCatalog({...options,readGoodshortApiPage:options.readGoodshortApiPage||(page=>readGoodshortApiPage(page,options))});return {...catalog,coverage:{...catalog.coverage,label:'官方英语热门列表 · 本次公开查询范围'},metric:{...catalog.metric,label:'官网公开原始计数',meaning:'官方英语热门列表的原始计数；与展示约值、旧详情路径独立，按真实有效读取时点计算观测变化。'}};}
 if(source.durable_catalog)return collectDurableCatalog(platform,options);
 const clock=options.clock||Date.now,readTimes=new Map(),read=async url=>{const html=await readOfficialDocument(url,{...options,timeout:8000});readTimes.set(url,new Date(clock()).toISOString());return html;};
 if(platform==='shortmax')return collectShortmaxCatalog(options);
 if(platform==='netshort')return withReadClocks(parseNetshortHot(await read(source.url)),readTimes);
 if(platform==='goodshort'){const first=await read(source.url);if(initialState(first).Browse?.bookList?.length===0)throw new Error('官网首目录返回0部作品；完整范围未采到，保留最近成功版');if(!hrefs(first).some(h=>new URL(h,source.url).href===source.url+'?page=2'))throw new Error('官网没有提供下一页');const second=await read(source.url+'?page=2'),third=hrefs(second).some(h=>new URL(h,source.url+'?page=2').href===source.url+'?page=3')?await read(source.url+'?page=3'):null;return withReadClocks(parseGoodshortPages(first,second,third),readTimes);}
 if(platform==='dramabox')return collectDramaboxCatalog(options);
 throw new Error('来源适配器尚未通过验收');
}
function checked(row,url,kind,heading,extras={}){return {work_id:row.work_id,platform:row.platform,language:row.language,original_title:row.original_title,url,status:'verified',kind,availability:'platform',verification_version:entryVersion(row.platform),evidence_url:url,evidence_title:heading,method:'official_href_page_identity_checked',checked_at:new Date().toISOString(),playback_verified:false,...extras};}
function assertBook(row,book){if(String(book.bookId)!==row.work_id||titleIdentity(book.bookName)!==titleIdentity(row.original_title)||languageCode(book.language)!==row.language)throw new Error('官方页面与作品ID、原名或语种不符');}
export async function verifyPlatformEntry(row,options={}){
 if(row.platform==='sceneweaver')return verifySceneweaverEntry(row,options);
 try{
  if(row.counter?.semantic_version===row.platform+'.viewCount.work-detail-public-v1'&&row.episode_metadata){
   const m=row.episode_metadata,url=officialUrl(row.platform,m.actual_href,'episode',row.work_id);
   if(!url||m.work_id!==row.work_id||m.language!==row.language||m.episode_number!==1)throw new Error('已采详情的首集元数据身份不符');
   const html=await readOfficialDocument(url,{...options,timeout:8000}),heading=text(html.match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/i)?.[1]);
   if(!titleIdentity(heading).includes(titleIdentity(row.original_title)))throw new Error('第一集页面标题不符');
   if(row.platform==='goodshort'){const s=initialState(html),book=s.BookRead?.bookInfo||s.BookInfoModule?.book,c=s.BookRead?.chapterInfo;assertBook(row,book||{});if(String(c?.bookId)!==row.work_id||Number(c.chapterName)!==1||String(c.id??c.chapterId)!==m.chapter_id)throw new Error('第一集页面章节身份不符');}
   else{const s=extractNextData(html).props?.pageProps;assertBook(row,s?.bookInfo||{});if(!/episode.?1\b/i.test(heading))throw new Error('第一集页面章节标题不符');}
   return checked(row,url,'platform_episode',heading,{episode_number:1,method:'captured_work_metadata_then_first_episode_page_identity_checked'});
  }
  const direct=['netshort','shortmax'].includes(row.platform),url=officialUrl(row.platform,row.candidate_url,direct?'episode':'work',row.work_id);if(!url)throw new Error('官网入口缺失或地址身份不符');
  const html=await readOfficialDocument(url,{...options,timeout:8000}),heading=text(html.match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/i)?.[1]);
  if(!titleIdentity(heading).includes(titleIdentity(row.original_title)))throw new Error('官方页面标题与作品不符');
  if(row.platform==='shortmax'){readShortmaxWork(html,row.work_id,row.original_title);return checked(row,url,'platform_episode',heading,{audio_language:'unknown',directory_locale:'en'});}
  if(row.platform==='netshort'){
   const books=findObjects(flightData(html),b=>String(b.shortPlayId||'')===row.work_id&&typeof b.shortPlayName==='string');
   if(!books.some(b=>titleIdentity(b.shortPlayNameNoHL||b.shortPlayName)===titleIdentity(row.original_title)&&languageCode(b.language)===row.language))throw new Error('官方剧集语种与作品身份待核对');
   return checked(row,url,'platform_episode',heading,{episode_number:1,method:'official_first_episode_href_identity_checked'});
  }
  let firstUrl,firstChapterId=null;
  if(row.platform==='goodshort'){
   const state=initialState(html).BookInfoModule,book=state?.book;assertBook(row,book||{});const c=state.firstChapterVo;
   if(String(c?.bookId)!==row.work_id||c.prevChapterId!==0||Number(c.chapterName)!==1||!/^0*1-\d+$/.test(c.chapterResourceUrl||''))throw new Error('官方第一集章节身份缺失');
   const api=row.counter?.semantic_version==='goodshort.viewCount.genres-search-public-v1';
   if(api){firstChapterId=String(c.id??c.chapterId??'');if(!/^\d+$/.test(firstChapterId)||c.chapterResourceUrl.match(/-(\d+)$/)?.[1]!==firstChapterId)throw new Error('公开列表作品的第一集章节ID不符');}
   firstUrl=hrefs(html).map(h=>officialUrl(row.platform,h,'episode',row.work_id)).find(url=>url&&(!api||new URL(url).pathname.endsWith('/'+c.chapterResourceUrl)));
  }else if(row.platform==='dramabox'){
   const data=extractNextData(html).props?.pageProps;assertBook(row,data?.bookInfo||{});const first=data?.chapterList?.[0];
   if(first?.index!==0||Number(first.indexStr)!==1)throw new Error('官方第一集章节缺失');
   firstUrl=hrefs(html).map(h=>officialUrl(row.platform,h,'episode',row.work_id)).find(u=>u&&u.includes('/'+first.id+'_'));
  }
  if(!firstUrl)throw new Error('官方尚未给出第一集直达地址');
  const episodeHtml=await readOfficialDocument(firstUrl,{...options,timeout:8000}),episodeHeading=text(episodeHtml.match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/i)?.[1]);
  if(!titleIdentity(episodeHeading).includes(titleIdentity(row.original_title)))throw new Error('第一集页面标题不符');
  if(row.platform==='goodshort'){const s=initialState(episodeHtml),book=s.BookRead?.bookInfo||s.BookInfoModule?.book,c=s.BookRead?.chapterInfo;assertBook(row,book||{});if(String(c?.bookId)!==row.work_id||Number(c.chapterName)!==1||firstChapterId&&String(c.id??c.chapterId)!==firstChapterId)throw new Error('第一集页面章节身份不符');}
  else{const s=extractNextData(episodeHtml).props?.pageProps;assertBook(row,s.bookInfo||{});if(!/episode.?1\b/i.test(episodeHeading))throw new Error('第一集页面章节标题不符');}
  return checked(row,firstUrl,'platform_episode',episodeHeading,{episode_number:1,...(firstChapterId?{method:'official_work_and_first_episode_identity_checked_v10',work_evidence_url:url,first_chapter_id:firstChapterId}:{})});
 }catch(error){return {work_id:row.work_id,platform:row.platform,language:row.language,original_title:row.original_title,status:'pending',url:null,reason:error.name==='AbortError'?'官方核对超时':String(error.message).slice(0,160),checked_at:new Date().toISOString(),playback_verified:false,...([403,429].includes(error.http_status)?{http_status:error.http_status,retry_after:error.retry_after}:{}),...(error.budget_until?{budget_until:error.budget_until,wait_reason:error.wait_reason}: {})};}
}

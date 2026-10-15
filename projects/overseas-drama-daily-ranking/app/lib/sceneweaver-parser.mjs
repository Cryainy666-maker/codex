// PURE SYNCHRONOUS PARSER CANDIDATE. No network/storage/clock/Node imports.
// The only dependency is the already-reviewed frozen public JSON helper.
// On integration its import can point to the corresponding baseline module.
import {flightData,findObjects,hrefs,text,safeInteger} from './public-page-data.mjs';

export const PARSER_VERSION='sceneweaver-originals-public-flight-v1';
export const ORIGINALS_URL='https://www.sceneweaver.ai/originals';
const HOST='https://www.sceneweaver.ai',ID=/^[A-Za-z0-9]{20}$/;
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const own=(v,k)=>Object.prototype.hasOwnProperty.call(v,k);
const isElement=v=>Array.isArray(v)&&v[0]==='$'&&v.length===4&&object(v[3]);
const children=v=>isElement(v)?v[3].children:undefined;
const fail=message=>{throw new Error('SceneWeaver parser：'+message);};
const cleanString=v=>typeof v==='string'&&text(v)?text(v):fail('必要原文缺失');
const canonical=u=>{const url=new URL(u,HOST);if(url.origin!==HOST||url.username||url.password||url.search||url.hash)fail('来源href不是已核正常官方路由');return url.href.replace(/\/$/,'');};
export const showIdentity=url=>{const value=canonical(url),m=new URL(value).pathname.match(/^\/originals\/([a-z0-9-]+)--([A-Za-z0-9]{20})$/);if(!m)fail('作品路由身份不符');return {show_id:m[2],show_url:value,slug:m[1]};};
const watchIdentity=url=>{const value=canonical(url),m=new URL(value).pathname.match(/^\/watch\/([A-Za-z0-9]{20})$/);if(!m)fail('发布视频路由身份不符');return {publication_id:m[1],watch_url:value};};
const stringify=v=>JSON.stringify(v);
const same=(a,b)=>stringify(a)===stringify(b);
const distinct=values=>[...new Map(values.map(v=>[stringify(v),v])).values()];
const only=(values,label)=>{const u=distinct(values);if(u.length!==1)fail(label+'必须恰好1个准确主槽位；实际'+u.length);return u[0];};
const elems=(scope,tag=null)=>findObjects(scope,v=>isElement(v)&&(tag===null||v[1]===tag));
function content(v){if(v===null||v===undefined||typeof v==='boolean')return '';if(typeof v==='string')return v.startsWith('$')?'':v;if(typeof v==='number')return String(v);if(isElement(v))return content(children(v));if(Array.isArray(v))return v.map(content).join('');return '';}
const words=v=>text(content(v));
const cls=v=>isElement(v)&&typeof v[3].className==='string'?v[3].className:'';
const requireHasher=hashValue=>{if(typeof hashValue!=='function')fail('需要同步SHA256 hashValue(string)');return value=>{const input=typeof value==='string'?value:JSON.stringify(value);if(typeof input!=='string')fail('hashValue输入不能序列化');const output=hashValue(input);if(typeof output!=='string'||!/^([a-f0-9]{64})$/.test(output))fail('hashValue必须同步返回小写SHA256 hex');return output;};};

function page(html){
 if(typeof html!=='string'||html.length===0||html.length>3*1024*1024)fail('正文不是有界原始HTML');
 flightData(html); // Reuse baseline JSON-only validation; never execute scripts.
 const parts=[];
 for(const match of html.matchAll(/<script[^>]*>self\.__next_f\.push\((\[[\s\S]*?\])\)\s*;?<\/script>/g)){const a=JSON.parse(match[1]);if(a[0]===1&&typeof a[1]==='string')parts.push(a[1]);}
 const model=new Map(),imports=new Map();
 for(const line of parts.join('').split('\n')){const m=line.match(/^([a-f0-9]+):(.*)$/s);if(!m)continue;const payload=m[2];if(payload.startsWith('I[')){const value=JSON.parse(payload.slice(1));imports.set(m[1],{module_id:value[0],chunks:value[1],export_name:value[2]});}else if(/^[[{]/.test(payload)){if(model.has(m[1]))fail('重复Flight模型ID');model.set(m[1],JSON.parse(payload));}}
 const memo=new Map();
 function resolve(v,chain=new Set()){
  if(typeof v==='string'){const ref=v.match(/^\$L?([a-f0-9]+)$/);if(!ref||!model.has(ref[1]))return v;if(memo.has(ref[1]))return memo.get(ref[1]);if(chain.has(ref[1]))fail('主数据引用循环');const next=new Set(chain);next.add(ref[1]);const out=resolve(model.get(ref[1]),next);memo.set(ref[1],out);return out;}
  if(Array.isArray(v))return v.map(x=>resolve(x,chain));if(object(v))return Object.fromEntries(Object.entries(v).map(([k,x])=>[k,resolve(x,chain)]));return v;
 }
 const values=[...model.values()].map(v=>resolve(v)),domHref=new Set(hrefs(html).filter(h=>h.startsWith('/')||h.startsWith(HOST)).map(h=>{try{return new URL(h,HOST).href;}catch{return '';}}));
 const matches=[...html.matchAll(/<link\b[^>]*rel=["']canonical["'][^>]*>/gi)],canon=matches.map(m=>m[0].match(/href=["']([^"']+)["']/i)?.[1]).filter(Boolean).map(canonical);
 return {html,values,imports,domHref,canonical:only(canon,'HTML canonical'),main:()=>only(elems(values,'main'),'主要main')};
}
function actualHref(doc,url){if(!doc.domHref.has(url))fail('主数据href没有在实际HTML anchor/link出现');return url;}
function titleOf(scope,tag){return cleanString(words(only(elems(scope,tag),tag+'标题')));}
function card(doc,node,{featured=false}={}){
 const candidates=elems(node).filter(e=>typeof e[3].href==='string'&&e[3].href.startsWith('/originals/')&&typeof e[3]['aria-label']==='string'&&e[3]['aria-label'].endsWith(' — show page'));
 const link=only(candidates,'作品卡主链接'),identity=showIdentity(link[3].href),title=cleanString(link[3]['aria-label'].slice(0,-' — show page'.length));
 actualHref(doc,identity.show_url);if(!featured&&link[2]!==identity.show_id)fail('卡片key与作品路由ID不符');
 if(featured&&titleOf(node,'h2')!==title)fail('Featured标题与实际链接标题不符');
 const media=only(elems(link).filter(e=>e[3].alt===title&&own(e[3],'poster')),'卡片媒体描述槽位');
 const first=featured?distinct(elems(node).filter(e=>typeof e[3].href==='string'&&/^\/watch\//.test(e[3].href)).map(e=>watchIdentity(e[3].href))):[];
 if(first.length>1)fail('Featured出现多个首集入口');if(first.length)actualHref(doc,first[0].watch_url);
 return {...identity,show_title:title,language:'und',language_basis:'No explicit audio-language field in this public scope',...(first.length?{first_episode_hint:first[0]}:{}),source_locator:featured?'Flight main / Featured Original section':'Flight main / declared shelf section / grid direct card',card_media_is_not_orientation_evidence:true,card_episode_badge_raw:words(node).match(/\d+\s*EP\b/)?.[0]||null};
}

export function parseOriginalsCore(html,options={}){
 const hash=requireHasher(options.hashValue);
 const doc=page(html);if(doc.canonical!==ORIGINALS_URL)fail('不是Originals目录canonical');const main=doc.main();if(titleOf(main,'h1')!=='The original slate.')fail('主目录标题改变');
 const countNode=only(elems(main,'div').filter(e=>Array.isArray(children(e))&&safeInteger(children(e)[0])!==null&&/^\d+ shows? on the shelf$/.test(words(e))),'作品数声明');
 const declared=children(countNode)[0];if(declared<1||declared>20000)fail('声明作品数无效');
 const shelf=only(elems(main,'section').filter(s=>elems(s,'div').some(e=>same(e,countNode))),'声明shelf section');
 const grid=only(elems(shelf,'div').filter(e=>/\bgrid\b/.test(cls(e))&&/\bgrid-cols-2\b/.test(cls(e))),'作品grid');
 const direct=children(grid);if(!Array.isArray(direct)||direct.some(e=>!isElement(e)))fail('grid直接卡片结构改变');
 const featured=only(elems(main,'section').filter(s=>elems(s,'div').some(e=>words(e)==='✦ Featured Original')),'Featured section');
 const shows=[card(doc,featured,{featured:true}),...direct.map(e=>card(doc,e))];
 if(new Set(shows.map(s=>s.show_id)).size!==shows.length||shows.length!==declared)fail('声明总数与主Featured+grid唯一作品不一致');
 const navigation=elems(main).filter(e=>typeof e[3].href==='string'&&(/\bnext\b|load more|more shows/i.test(words(e))||e[3].rel==='next'));if(navigation.length)fail('出现未核对的目录后续入口，需要更新遍历契约');
 return {parser_version:PARSER_VERSION,source_url:ORIGINALS_URL,source_html_sha256:hash(html),source_shape:'Flight React main: Featured1 + declared shelf/grid; no original shows[] array or JSON-LD observed',declared_count:declared,shows,next_href:null,declared_scope_complete:true,platform_catalogue_complete:false,scope_label:'官方Originals本页声明集合；不等于全站public feed或平台全集'};
}

function durationSeconds(raw){const m=raw.match(/^(?:(\d+)h\s*)?(?:(\d+)m\s*)?(?:(\d+)s)?$/);if(!m||!m.slice(1).some(Boolean))return null;const n=Number(m[1]||0)*3600+Number(m[2]||0)*60+Number(m[3]||0);return Number.isSafeInteger(n)&&n>=0?n:null;}
export function parseShowCore(html,expected,options={}){
 const hash=requireHasher(options.hashValue);
 const identity=showIdentity(expected?.show_url),expectedTitle=cleanString(expected.show_title),doc=page(html);if(doc.canonical!==identity.show_url||expected.show_id!==identity.show_id)fail('show canonical/期望ID不符');
 const main=doc.main(),show_title=titleOf(main,'h1');if(show_title!==expectedTitle)fail('主作品标题不符');
 const hero=only(elems(main,'section').filter(s=>elems(s,'h1').length===1),'作品hero');
 const declaredNode=only(elems(hero,'span').filter(e=>Array.isArray(children(e))&&safeInteger(children(e)[0])!==null&&/^\d+ episodes? · Free$/.test(words(e))),'作品集数声明');
 const declared=children(declaredNode)[0];if(declared<1||declared>20000)fail('集数声明无效');
 const lists=elems(main,'ul').filter(e=>/divide-y/.test(cls(e))&&Array.isArray(children(e))&&children(e).every(x=>isElement(x)&&x[1]==='li'));
 const list=only(lists,'Episodes主列表'),episodes=children(list).map((li,index)=>{
  const link=only(elems(li).filter(e=>typeof e[3].href==='string'&&/^\/watch\//.test(e[3].href)),'集列表链接'),id=watchIdentity(link[3].href);actualHref(doc,id.watch_url);if(li[2]!==id.publication_id)fail('集列表li key与真实href不符');
  const numberNode=only(elems(li,'div').filter(e=>Array.isArray(children(e))&&children(e)[0]==='EP.'),'集序槽位'),number=children(numberNode)[1];if(!Number.isSafeInteger(number)||number!==index+1)fail('集序不是声明顺序的连续1..N');
  const title=words(only(elems(li,'div').filter(e=>/\btruncate\b/.test(cls(e))&&/\bfont-medium\b/.test(cls(e))),'集标题槽位'));
  const raw=words(only(elems(li,'div').filter(e=>/\btext-2xs\b/.test(cls(e))),'集时长展示槽位'));
  return {...id,episode_number:number,publication_title:cleanString(title),declared_duration_text:raw,declared_duration_seconds:durationSeconds(raw),actual_media_duration_seconds:null};
 });
 if(episodes.length!==declared||new Set(episodes.map(e=>e.publication_id)).size!==declared)fail('主Episodes列表与声明集数不一致');
 const first=distinct(elems(hero).filter(e=>typeof e[3].href==='string'&&/^\/watch\//.test(e[3].href)).map(e=>watchIdentity(e[3].href)));if(first.length!==1||first[0].publication_id!==episodes[0].publication_id)fail('hero WatchEP1与主集列表不一致');
 const production=only(elems(main,'section').filter(s=>elems(s,'div').some(e=>words(e)==='This show was made with SceneWeaver.')),'具体作品制作声明');
 const statement=words(only(elems(production,'p'),'制作声明原文'));if(statement!=='Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.')fail('作品制作声明改变，需要重新核对');
 const synopsis=words(only(elems(hero,'p'),'官方作品简介'));
 return {parser_version:PARSER_VERSION,...identity,show_title,language:'und',declared_episode_count:declared,episodes,first_episode:episodes[0],episode_set_hash:hash(episodes.map(e=>({id:e.publication_id,episode_number:e.episode_number}))),synopsis,production_statement:{heading:'This show was made with SceneWeaver.',excerpt:statement,source_url:identity.show_url,locator:'Flight main / specific show production section',classification_confirmed:false},source_html_sha256:hash(html),source_locator:'Flight main / hero + resolved Episodes ul/li',media_style_or_orientation_confirmed:false};
}

function assetDescriptor(value,hash){if(value===null||value===undefined||value==='')return null;if(typeof value!=='string')fail('媒体URI字段类型改变');let u;try{u=new URL(value);}catch{fail('媒体URI无效');}if(u.protocol!=='https:'||u.username||u.password)fail('媒体URI不符合公开HTTPS描述');return {url_sha256:hash(value),host:u.hostname,path_sha256:hash(u.pathname),has_query:!!u.search,query_keys:[...u.searchParams.keys()].sort(),source_claims_immutable_version:false};}
export function parseWatchCore(html,expected,options={}){
 const hash=requireHasher(options.hashValue);
 if(!expected?.show||!Array.isArray(expected.show.episodes))fail('需要准确show manifest');
 const show=expected.show,identity=watchIdentity(expected.watch_url),member=show.episodes.find(e=>e.publication_id===identity.publication_id);if(!member||member.episode_number!==expected.episode_number)fail('期望publication不在准确show成员列表');
 const doc=page(html);if(doc.canonical!==identity.watch_url)fail('watch canonical不符');
 const candidates=findObjects(doc.values,e=>isElement(e)&&object(e[3].pub)&&object(e[3].series)&&same(Object.keys(e[3]).sort(),['pub','series']));
 const node=only(candidates,'WatchClient props.pub/props.series'),moduleRef=String(node[1]).match(/^\$L([a-f0-9]+)$/),module=moduleRef?doc.imports.get(moduleRef[1]):null;
 if(!module||module.module_id!==731054||module.export_name!=='default')fail('已核WatchClient模块角色改变');
 const {pub,series}=node[3];if(pub.id!==identity.publication_id||!ID.test(pub.id)||!doc.html.includes('data-pub-id="'+pub.id+'"'))fail('主播放器发布ID与HTML不一致');
 if(canonical(series.showUrl)!==show.show_url||text(series.seriesTitle)!==show.show_title||series.episodeNumber!==member.episode_number||!Array.isArray(series.episodes))fail('series上下文的show/集序不符');
 const expectedList=show.episodes.map(e=>({id:e.publication_id,episodeNumber:e.episode_number,title:e.publication_title,durationSeconds:e.declared_duration_seconds}));
 const actualList=series.episodes.map(e=>({id:e.id,episodeNumber:e.episodeNumber,title:text(e.title),durationSeconds:e.durationSeconds}));
 if(!same(actualList,expectedList))fail('watch完整series成员/集序/标题/声明时长与show manifest不一致');
 const next=show.episodes[member.episode_number]?.publication_id||null;if(series.nextEpisodeId!==next)fail('下一集/末集终点与manifest不符');
 const value=safeInteger(pub.viewCount),likes=safeInteger(pub.likeCount);if(value===null||likes===null)fail('主publication计数不是非负安全整数');
 const title=cleanString(pub.title);if(title!==member.publication_title)fail('主publication章节标题与准确manifest不符');
 const descriptor={publication_id:pub.id,video:assetDescriptor(pub.videoUrl,hash),stills:Array.isArray(pub.stills)?pub.stills.map(s=>assetDescriptor(typeof s==='string'?s:s?.url,hash)):fail('stills格式改变'),slideshow_sha256:pub.slideshow===null?null:hash(pub.slideshow),has_captions:pub.hasCaptions===true};
 return {parser_version:PARSER_VERSION,...identity,show_id:show.show_id,show_title:show.show_title,publication_title:title,episode_number:member.episode_number,language:'und',edition:'public_release_unspecified',language_basis:'No explicit audio-language field in exact public WatchClient pub/series',owner_name:cleanString(pub.ownerName),owner_id:null,counter:{field:'viewCount',value,precision:'public_integer',entity:'single_publication',statistics_updated_at:null},likes:{field:'likeCount',value:likes,precision:'public_integer'},description:typeof pub.description==='string'?text(pub.description):null,episode_set_hash:show.episode_set_hash,series_member_count:actualList.length,next_episode_id:next,media_version:'sceneweaver-public-descriptor-v1:'+hash(descriptor),media_version_kind:'hash_of_public_descriptor_not_video_content_or_official_immutable_version',media_descriptor:descriptor,declared_duration_seconds:member.declared_duration_seconds,actual_media_duration_seconds:null,orientation:'unknown',playback_verified:false,source_html_sha256:hash(html),source_locator:'WatchClient(module731054) React props.pub; membership from props.series',excluded_public_fields:['captionToken'],source_publication_title_can_differ_from_show_title:true};
}

import {readOfficialDocument,titleIdentity,identity} from './source-adapters.mjs';
import {text,hrefs,safeInteger} from './public-page-data.mjs';
import {sourceById,entryVersion} from './source-registry.mjs';
import {officialUrl} from './platform-adapters.mjs';
export function nuxtPublicData(html){
 const m=html.match(/<script[^>]*id=["']__NUXT_DATA__["'][^>]*>([\s\S]*?)<\/script>/i);if(!m)throw new Error('官网公开剧集数据缺失');let a;try{a=JSON.parse(m[1]);}catch{throw new Error('官网剧集数据格式改变');}
 if(!Array.isArray(a)||a.length>20000)throw new Error('官网剧集结构改变');
 const visited=new Map();function ref(i,depth=0){if(i===-1)return undefined;if(!Number.isInteger(i)||i<0||i>=a.length||depth>60)throw new Error('官网JSON引用不完整');if(visited.has(i))return visited.get(i);const v=a[i];if(v===null||typeof v!=='object')return v;
  if(Array.isArray(v)){if(typeof v[0]==='string'){if(['Ref','Reactive','ShallowReactive','ShallowRef'].includes(v[0]))return ref(v[1],depth+1);if(v[0]==='Set')return v.slice(1).map(x=>ref(x,depth+1));throw new Error('官网JSON包装结构改变');}const out=[];visited.set(i,out);for(const k of v)out.push(ref(k,depth+1));return out;}
  const out={};visited.set(i,out);for(const [k,r] of Object.entries(v)){if(['__proto__','constructor','prototype'].includes(k))throw new Error('官网JSON属性无效');out[k]=ref(r,depth+1);}return out;
 }
 // Decode only root.data. Homepage Pinia examples are deliberately never consulted.
 let root=a[0];if(Array.isArray(root)&&['ShallowReactive','Reactive'].includes(root[0]))root=a[root[1]];
 if(!root||typeof root!=='object'||Array.isArray(root)||!Number.isInteger(root.data))throw new Error('官网JSON根结构改变');return ref(root.data);
}
export function shortmaxCandidates(html){
 const links=hrefs(html),works=new Map();for(const m of html.matchAll(/<a\b[^>]*href=["']([^"']+)["'][^>]*>([\s\S]*?)<\/a>/gi)){
  const id=m[1].match(/^\/drama\/[^/]+-(\d+)\/?$/)?.[1];if(!id)continue;const title=text(m[2])||text(m[2].match(/<img[^>]*alt=["']([^"']+)["']/i)?.[1]);
  if(!works.has(id))works.set(id,{work_id:id,original_title:null,candidate_url:links.map(h=>officialUrl('shortmax',h,'episode',id)).find(Boolean)||null,native_rank:works.size+1});
  const candidate=works.get(id);if(!candidate.original_title&&title&&title.length<=500)candidate.original_title=title;
 }
 if([...works.values()].some(r=>!r.original_title||!r.candidate_url))throw new Error('官网首页作品的原名或第一集入口缺失，不能当完整目录');
 if(works.size<20||works.size>300)throw new Error('官网真实作品目录数量异常');return {candidates:[...works.values()],discovered:works.size};
}
export function readShortmaxWork(html,id,expected){
 const response=nuxtPublicData(html)['shortPlay-'+id],b=response?.data;
 if(response?.code!==0||String(b?.shortPlayId)!==String(id)||titleIdentity(b.shortPlayName)!==titleIdentity(expected)||safeInteger(b.playNum)===null||safeInteger(b.collectNum)===null||!Array.isArray(b.episodeList)||b.episodeList[0]?.episodeNum!==1)throw new Error('官网剧集身份、第一集或计数字段不符');
 const heading=text(html.match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/i)?.[1]);if(!titleIdentity(heading).includes(titleIdentity(expected))||!/episode\s*1\b/i.test(heading))throw new Error('官网第一集标题不符');
 return {book:b,heading};
}
export async function collectShortmaxCatalog(options={}){
 const source=sourceById('shortmax'),clock=options.clock||Date.now,start=clock(),budget=options.catalogBudgetMs||100000;
 let checkpoint=options.catalogCheckpoint;if(checkpoint&&clock()-Date.parse(checkpoint.started_at)>5*60000)checkpoint=null;
 if(!checkpoint){const html=await readOfficialDocument(source.url,{...options,timeout:8000}),parsed=shortmaxCandidates(html);checkpoint={...parsed,rows:[],entries:[],cursor:0,started_at:new Date(clock()).toISOString()};}
 while(checkpoint.cursor<checkpoint.candidates.length){
  if(clock()-start+9000>budget){const e=new Error('官方作品页分段采集中');e.catalog_checkpoint=checkpoint;throw e;}
  const slice=checkpoint.candidates.slice(checkpoint.cursor,checkpoint.cursor+4);
  const result=await Promise.all(slice.map(async candidate=>{const html=await readOfficialDocument(candidate.candidate_url,{...options,timeout:8000}),{book:b,heading}=readShortmaxWork(html,candidate.work_id,candidate.original_title);
   const row={...candidate,platform:'shortmax',language:'unknown',directory_locale:'en',audio_language:'unknown',source_read_at:new Date(clock()).toISOString(),episodes:b.episodeList.length,tags:[],content_kind:'series',source_url:source.url,candidate_method:'official_href',counter:{field:'playNum',value:b.playNum,raw_display:text(b.convertPlayNum),precision:'public_integer',growth_supported:true,semantic_version:'shortmax.playNum.en-page-v1',scope:'official_public_field'},collection:{field:'collectNum',value:b.collectNum,raw_display:text(b.convertCollectNum),precision:'public_integer'},native_positions:[{section:'本次官网首页公开候选',position:candidate.native_rank}],source_fields:{playNum:b.playNum,collectNum:b.collectNum,convertPlayNum:text(b.convertPlayNum),convertCollectNum:text(b.convertCollectNum),lockBegin:safeInteger(b.lockBegin)}};row.id=identity(row);
   const entry={work_id:row.work_id,platform:'shortmax',language:row.language,original_title:row.original_title,url:candidate.candidate_url,status:'verified',kind:'platform_episode',availability:'platform',verification_version:entryVersion('shortmax'),evidence_url:candidate.candidate_url,evidence_title:heading,method:'official_first_episode_ssr_identity_checked',checked_at:new Date(clock()).toISOString(),playback_verified:false,audio_language:'unknown',directory_locale:'en',episode_number:1};return {row,entry};
  }));checkpoint.rows.push(...result.map(x=>x.row));checkpoint.entries.push(...result);checkpoint.cursor+=slice.length;
 }
 if(clock()-Date.parse(checkpoint.started_at)>5*60000)throw new Error('采集跨度超过5分钟，保留成功版并重读');
 return {platform:'shortmax',language:'en-page',source_url:source.url,source_kind:'official_catalog',rows:checkpoint.rows,entries:checkpoint.entries,coverage:{kind:'public_directory_work_pages',label:'本次官网首页公开候选及作品页',candidate_count:checkpoint.rows.length,discovered_directory_count:checkpoint.discovered,read_complete:true,platform_catalogue_complete:false,started_at:checkpoint.started_at,completed_at:new Date(clock()).toISOString(),max_capture_span_seconds:300,audio_language:'unknown'},metric:{field:'playNum',label:'官网公开播放字段',ranking_mode:'counter',precision:'public_integer',growth_supported:true,semantic_version:'shortmax.playNum.en-page-v1',meaning:'仅比较官网playNum字段，不宣称真实观看事件；官网字段可经运营调整，原音语种尚未公开。'}};
}

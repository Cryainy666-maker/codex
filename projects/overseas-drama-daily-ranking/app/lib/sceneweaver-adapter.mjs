import {readOfficialRecord} from './source-adapters.mjs';
import {ORIGINALS_URL} from './sceneweaver-parser.mjs';
import {SCENE_CONTRACT,SCENE_SPAN_MS,SCENE_SEMANTIC,parseSceneOriginals,parseSceneShow,parseSceneWatch,prepareSceneArchive,sceneCoverage,sceneClockFields,validateSceneArchive} from './sceneweaver-schema.mjs';
import {redactSceneDocument} from './sceneweaver-document.mjs';
const iso=at=>new Date(at).toISOString();
export async function collectSceneweaverCatalog(options={}){
 const clock=options.clock||Date.now,start=clock(),budget=options.catalogBudgetMs||100000;
 let checkpoint=options.catalogCheckpoint;
 if(checkpoint&&(checkpoint.version!==11||checkpoint.contract!==SCENE_CONTRACT||clock()-Date.parse(checkpoint.started_at)>SCENE_SPAN_MS))checkpoint=null;
 const requireTime=()=>{if(clock()-start+9000>budget){if(!checkpoint)throw new Error('本次预算不足以开始真实目录读取');const error=new Error('官方AI目录逐集核验中');error.catalog_checkpoint=checkpoint;throw error;}};
 const read=async url=>{requireTime();const raw=await readOfficialRecord(url,{...options,timeout:8000,clock});return redactSceneDocument(raw);};
 if(!checkpoint){
  const started_at=iso(clock()),opening=await read(ORIGINALS_URL),catalogue=await parseSceneOriginals(opening.html);
  checkpoint={version:11,contract:SCENE_CONTRACT,started_at,cursor:0,candidates:catalogue.shows,archive:{version:11,contract:SCENE_CONTRACT,platform:'sceneweaver',id:crypto.randomUUID(),started_at,catalogue_open:opening,shows:[],catalogue_close:null,completed_at:null}};
 }
 while(checkpoint.cursor<checkpoint.candidates.length){
  if(clock()-Date.parse(checkpoint.started_at)>SCENE_SPAN_MS)throw new Error('完整逐集采集超过五分钟；保留上次成功观测');
  const candidate=checkpoint.candidates[checkpoint.cursor];let item=checkpoint.archive.shows[checkpoint.cursor];
  if(!item){const opening=await read(candidate.show_url);await parseSceneShow(opening.html,candidate);item={show_id:candidate.show_id,open:opening,episodes:[],close:null};checkpoint.archive.shows.push(item);}
  const show=await parseSceneShow(item.open.html,candidate);
  for(let index=item.episodes.length;index<show.episodes.length;index++){
   const member=show.episodes[index],document=await read(member.watch_url);
   await parseSceneWatch(document.html,{show,watch_url:member.watch_url,episode_number:member.episode_number});
   item.episodes.push({publication_id:member.publication_id,document});
  }
  item.close=await read(candidate.show_url);const closed=await parseSceneShow(item.close.html,candidate);
  if(closed.episode_set_hash!==show.episode_set_hash)throw new Error('作品剧集成员在读取中改变；不保存混合观测');
  checkpoint.cursor++;
 }
 checkpoint.archive.catalogue_close=await read(ORIGINALS_URL);checkpoint.archive.completed_at=iso(clock());
 const {archive,derived}=await prepareSceneArchive(checkpoint.archive),coverage=sceneCoverage(archive,derived);
 const observation={platform:'sceneweaver',min_reader:11,at_ms:clock(),observed_at:iso(clock()),coverage,...sceneClockFields(derived)};
 // Use one actual instant for at_ms and its ISO representation.
 observation.observed_at=iso(observation.at_ms);
 await validateSceneArchive(observation,archive,derived.rows);
 return {platform:'sceneweaver',language:'und',source_url:ORIGINALS_URL,source_kind:'official_originals_series',rows:derived.rows,entries:derived.entries,source_archive:archive,coverage,
  metric:{field:'sum(publication.viewCount)',label:'声明剧集公开计数之和',semantic_version:SCENE_SEMANTIC,precision:'public_integer',growth_supported:true,meaning:'官方Originals精确声明成员逐集公开计数的合计；非官网原生整剧指标、非独立人数。成员或媒体描述符变化不跨集合相减，音轨语种未公开。'}};
}
export async function verifySceneweaverEntry(row,options={}){
 try{
  const opening=await redactSceneDocument(await readOfficialRecord(row.source_url,options)),candidate={show_id:row.work_id,show_title:row.original_title,show_url:row.source_url},show=await parseSceneShow(opening.html,candidate),first=show.episodes[0];
  if(first.watch_url!==row.candidate_url||first.publication_id!==row.source_fields?.first_publication_id)throw new Error('公开第一集身份已改变');
  const document=await redactSceneDocument(await readOfficialRecord(first.watch_url,options)),pub=await parseSceneWatch(document.html,{show,watch_url:first.watch_url,episode_number:1});
  if(pub.media_version!==row.source_fields?.first_media_version)throw new Error('第一集公开媒体描述符已改变');
  return {work_id:row.work_id,platform:'sceneweaver',language:row.language,original_title:row.original_title,url:first.watch_url,status:'verified',kind:'platform_episode',availability:'platform',verification_version:'official-sceneweaver-entry-v11',evidence_url:first.watch_url,work_evidence_url:row.source_url,evidence_title:pub.publication_title,method:'official_show_all_members_and_first_publication_v11',first_publication_id:pub.publication_id,media_version:pub.media_version,episode_number:1,checked_at:document.trace.response_completed_at,playback_verified:false};
 }catch(error){return {work_id:row.work_id,platform:'sceneweaver',language:row.language,original_title:row.original_title,status:'pending',url:null,checked_at:new Date((options.clock||Date.now)()).toISOString(),reason:String(error.message).slice(0,160),playback_verified:false,...([403,429].includes(error.http_status)?{http_status:error.http_status,retry_after:error.retry_after}:{}),...(error.budget_until?{budget_until:error.budget_until,wait_reason:error.wait_reason}:{})};}
}

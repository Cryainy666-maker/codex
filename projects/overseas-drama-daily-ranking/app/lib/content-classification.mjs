// Current verified registry view only. No network, storage, keyword inference, or clock reads.
import {CLASSIFICATION_REGISTRY} from './content-classification-registry.mjs';
export const CONTENT_FILTERS=Object.freeze(['ai_portrait','ai_animation','conventional','pending','all']);
export const CLASSIFICATION_POLICY=Object.freeze({version:'ai-photoreal-portrait-narrative-v2',registry_schema:'classification-registry-v1',record_schema:'classification-record-v1',evidence_schema:'classification-evidence-v1',sampled_evidence_schema:'classification-evidence-v2',basis:'current_verified_registry',main_requires:Object.freeze(['ai_generated_core_visuals','photoreal_human_style','portrait','narrative_drama']),series_requires:'every_declared_publication_exact_version',secondary_orientation:'may_be_unknown_and_displayed',history:'current_verified_membership_only_not_historical_decision'});
const LABELS={category:{ai_portrait:'AI真人竖屏',ai_animation:'AI漫剧',conventional:'普通真人',pending:'待确认',other:'不符合主榜条件'},production_method:{ai_generated_core_visuals:'AI生成核心画面',ai_assisted_only:'仅AI辅助',conventional_filmed:'已核实拍制作',mixed_or_unclear:'混合或未明确',unknown:'制作方式待核'},visual_medium:{photoreal_human_style:'真人风格画面',animation:'动画画面',mixed_or_unclear:'混合形态',unknown:'画面形态待核'},orientation:{portrait:'竖屏正片',landscape:'横屏正片',square:'方形正片',mixed:'混合画幅',unknown:'正片画幅待核'},narrative_kind:{narrative_drama:'叙事正片',non_narrative:'非叙事正片',unknown:'叙事范围待核'}};
const AXES=['production_method','visual_medium','orientation','narrative_kind'],HASH=/^[a-f0-9]{64}$/;
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v),nonempty=v=>typeof v==='string'&&v.trim().length>0&&v.length<=4000;
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b),clone=v=>structuredClone(v),finite=v=>typeof v==='number'&&Number.isFinite(v);
const fail=reason=>{throw new Error(reason);};
function https(value){if(!nonempty(value))return null;try{const url=new URL(value);return url.protocol==='https:'&&!url.username&&!url.password&&!url.hash&&!url.port?url.href:null;}catch{return null;}}
function time(value){return typeof value==='string'&&Number.isFinite(Date.parse(value))?Date.parse(value):NaN;}
function base(registryVersion,reasons=[]){return {category:'pending',label:LABELS.category.pending,production_method:'unknown',production_label:LABELS.production_method.unknown,visual_medium:'unknown',visual_label:LABELS.visual_medium.unknown,orientation:'unknown',orientation_label:LABELS.orientation.unknown,narrative_kind:'unknown',narrative_label:LABELS.narrative_kind.unknown,main_eligible:false,reasons,evidence:[],policy_version:CLASSIFICATION_POLICY.version,registry_version:registryVersion,verified_at:null,basis:'current_verified_registry'};}
function subjectFor(row,registryVersion){
 if(!object(row)||!nonempty(row.platform)||!nonempty(row.language)||!nonempty(row.work_id)||row.id!==row.platform+':'+row.language+':'+row.work_id||!nonempty(row.original_title))fail('作品身份、实际语言或原名缺失');
 const source=row.source_fields?.classification_subject,direct=row.classification_subject;
 if(source!==undefined&&direct!==undefined&&!equal(source,direct))fail('两处媒体版本映射不一致');
 const binding=source??(String(registryVersion).startsWith('synthetic-')?direct:null);
 if(!object(binding)||!nonempty(binding.media_version)||!['original','remix','dubbed','recut','public_release_unspecified'].includes(binding.edition))fail('缺少准确媒体版本或发布方式映射');
 if(row.entry?.status!=='verified'||!nonempty(row.entry.verification_version)||!https(row.entry.url)||https(binding.entry_url)!==https(row.entry.url))fail('缺少与媒体版本对应的已核原片入口');
 return {id:row.id,platform:row.platform,work_id:row.work_id,language:row.language,original_title:row.original_title,media_version:binding.media_version,entry_url:https(binding.entry_url),edition:binding.edition};
}
function sameSubject(a,b){if(!object(a)||!object(b))return false;const keys=['id','platform','work_id','language','original_title','media_version','entry_url','edition'];return keys.every(key=>nonempty(a[key])&&nonempty(b[key])&&(key==='entry_url'?https(a[key])!==null&&https(a[key])===https(b[key]):a[key]===b[key]));}
function positiveSize(value){return object(value)&&Number.isSafeInteger(value.width)&&Number.isSafeInteger(value.height)&&value.width>0&&value.height>0&&value.width<=100000&&value.height<=100000;}
function aspect(value){return value.height>value.width?'portrait':value.width>value.height?'landscape':'square';}
function geometryOrientation(g,verifiedAt){
 if(!object(g)||!positiveSize(g.player)||!positiveSize(g.display)||!positiveSize(g.effective)||g.css_crop!==false||!['native_frame','player_letterbox','embedded_landscape','embedded_portrait','mixed_story_frames'].includes(g.composition))fail('播放证据缺少有效画面、显示/播放器几何或存在CSS裁切');
 if(!['available','not_normally_available'].includes(g.metadata_status))fail('视频尺寸元数据可读性未记录');
 if(g.metadata_status==='available'){
  const e=g.encoded,m=g.metadata;if(!positiveSize(e)||![0,90,180,270].includes(e.rotation_degrees)||!Number.isSafeInteger(e.sar_num)||!Number.isSafeInteger(e.sar_den)||e.sar_num<1||e.sar_den<1||e.sar_num>10000||e.sar_den>10000||!object(m)||!nonempty(m.field_path)||!HASH.test(m.content_sha256||'')||!Number.isFinite(time(m.observed_at))||time(m.observed_at)>verifiedAt)fail('正常可读的视频尺寸、旋转、SAR或元数据出处缺失');
  const rotated=e.rotation_degrees===90||e.rotation_degrees===270,w=rotated?e.height*e.sar_den:e.width*e.sar_num,h=rotated?e.width*e.sar_num:e.height*e.sar_den;
  if(w*g.display.height!==h*g.display.width)fail('编码旋转/SAR与正常显示比例矛盾');
 }else if(g.encoded!==null||g.metadata!==null)fail('元数据不可正常读取时不可填写猜测的编码值');
 const display=aspect(g.display),effective=aspect(g.effective);
 if(g.composition==='mixed_story_frames')return 'mixed';
 if(g.composition==='embedded_landscape'){if(effective!=='landscape')fail('内嵌横片声明与有效画面矛盾');return 'landscape';}
 if(g.composition==='embedded_portrait'){if(display!=='landscape'||effective!=='portrait')fail('内嵌竖素材声明与显示/有效画面矛盾');return 'unknown';}
 if(display!==effective)fail('主叙事有效画面与正常显示方向矛盾');return effective;
}
function validatePlayback(e,subject){
 if(e.kind!=='official_playback_review'||e.source_kind!=='official_player'||e.review_scope!=='actual_main_program'||https(e.source_url)!==subject.entry_url||!object(e.playback)||e.playback.entry_url!==subject.entry_url||e.playback.media_version!==subject.media_version||e.playback.edition!==subject.edition||!Array.isArray(e.playback.samples)||e.playback.samples.length<1||e.playback.samples.length>100)fail('缺少同媒体版本官方正片实际播放证据');
 const sampled=e.schema_version===CLASSIFICATION_POLICY.sampled_evidence_schema;
 if(sampled&&(e.review_method!=='sampled_frames'||e.playback.media_reference?.hash_kind!=='url_string_sha256'||!https(e.playback.media_reference.url)||!HASH.test(e.playback.media_reference.sha256||'')||!finite(e.playback.duration_seconds)||e.playback.duration_seconds<=0||e.playback.audio_language!=='unknown'))fail('抽样证据缺少真实媒体引用、时长或未知音轨声明');
 if(!sampled&&e.review_method!==undefined&&e.review_method!=='reviewed_interval')fail('旧区间证据不能伪装新抽样格式');
 const orientations=[],visuals=[],narratives=[];
 for(const sample of e.playback.samples){const validTime=sampled?finite(sample.at_seconds)&&sample.at_seconds>=0&&sample.at_seconds<e.playback.duration_seconds&&sample.start_seconds===undefined&&sample.end_seconds===undefined:finite(sample.start_seconds)&&finite(sample.end_seconds)&&sample.start_seconds>=0&&sample.end_seconds>sample.start_seconds;
  if(!object(sample)||!validTime||!HASH.test(sample.frame_sha256||'')||!HASH.test(sample.review_sha256||'')||!['photoreal_human_style','animation','mixed_or_unclear'].includes(sample.visual_medium)||!(sampled?['narrative_drama','non_narrative','unknown']:['narrative_drama','non_narrative']).includes(sample.narrative_kind)||!nonempty(sample.visual_basis)||!nonempty(sample.narrative_basis))fail('播放样本缺少真实点位/区间、帧/审阅记录或叙事形态依据');orientations.push(geometryOrientation(sample.geometry,time(e.verified_at)));visuals.push(sample.visual_medium);narratives.push(sample.narrative_kind);}
 // A sampled frame can establish visual style and geometry without establishing a story.
 // Unknown never becomes a positive narrative decision; explicit negative evidence stays negative.
 const orientation=orientations.includes('unknown')?'unknown':new Set(orientations).size>1?'mixed':orientations[0],visual_medium=new Set(visuals).size>1?'mixed_or_unclear':visuals[0],narrative_kind=narratives.includes('non_narrative')?'non_narrative':narratives.includes('unknown')?'unknown':'narrative_drama';
 return {orientation,visual_medium,narrative_kind};
}
function validateEvidence(e,subject,verifiedAt){
 if(!object(e)||![CLASSIFICATION_POLICY.evidence_schema,CLASSIFICATION_POLICY.sampled_evidence_schema].includes(e.schema_version)||e.schema_version===CLASSIFICATION_POLICY.sampled_evidence_schema&&e.kind!=='official_playback_review'||!nonempty(e.id)||!sameSubject(e.subject,subject)||!https(e.source_url)||!nonempty(e.locator)||!nonempty(e.excerpt)||!HASH.test(e.content_sha256||'')||!Number.isFinite(time(e.observed_at))||!Number.isFinite(time(e.verified_at))||time(e.observed_at)>time(e.verified_at)||time(e.verified_at)>verifiedAt||!nonempty(e.verified_by)||e.scope!=='exact_work_version'||e.status!=='confirmed')fail('分类证据引用、身份/版本、范围、hash或核验时钟无效');
 if(e.kind==='production_statement'){
  const identity=e.publisher_identity;if(!['official_work_publisher','verified_original_creator'].includes(e.source_kind)||e.statement_subject!=='core_visual_production'||!object(identity)||!nonempty(identity.publisher_id)||!https(identity.source_url)||!nonempty(identity.locator)||!nonempty(identity.excerpt)||!HASH.test(identity.content_sha256||'')||!Number.isFinite(time(identity.observed_at))||time(identity.observed_at)>time(e.verified_at)||!['ai_generated_core_visuals','ai_assisted_only','conventional_filmed','mixed_or_unclear'].includes(e.production_method))fail('缺少准确作品级官方/原作者核心画面制作声明');
  return {production_method:e.production_method};
 }
 if(e.kind==='official_playback_review')return validatePlayback(e,subject);
 fail('标题、剧情、评论、FAQ、海报或入口类型不能替代制作/正片证据');
}
function confirmedAxes(record,subject){
 if(record.schema_version!==CLASSIFICATION_POLICY.record_schema||record.policy_version!==CLASSIFICATION_POLICY.version||record.status!=='confirmed'||!nonempty(record.id)||!Number.isFinite(time(record.verified_at))||!nonempty(record.verified_by)||!object(record.decisions)||!Array.isArray(record.evidence)||record.evidence.length>100)fail('分类决议格式、策略版本或核验状态无效');
 const supports=new Map(),evidence=[];
 for(const e of record.evidence){if(supports.has(e?.id))fail('分类证据ID重复');const supported=validateEvidence(e,subject,time(record.verified_at));supports.set(e.id,supported);evidence.push({id:e.id,kind:e.kind,source_url:e.source_url,locator:e.locator,excerpt:e.excerpt,content_sha256:e.content_sha256,observed_at:e.observed_at,verified_at:e.verified_at,verified_by:e.verified_by,scope:e.scope,subject:clone(e.subject)});}
 for(const axis of AXES){const known=new Set([...supports.values()].map(s=>s[axis]).filter(value=>value!==undefined&&value!=='unknown'));if(known.size>1)fail('同作品有效证据之间存在冲突');}
 const values={};for(const axis of AXES){const decision=record.decisions[axis];if(!object(decision)||!Object.prototype.hasOwnProperty.call(LABELS[axis],decision.value)||!['confirmed','unknown','contested'].includes(decision.status)||!Array.isArray(decision.evidence_refs)||new Set(decision.evidence_refs).size!==decision.evidence_refs.length)fail('四轴决议缺失或未知枚举');if(decision.status==='contested')fail('分类证据存在未解决冲突');
  if(decision.status==='unknown'){if(decision.value!=='unknown'||decision.evidence_refs.length)fail('未知轴不得伪装已确认数值或证据');values[axis]='unknown';continue;}
  if(decision.value==='unknown'||!decision.evidence_refs.length)fail('已确认轴缺少具体证据');for(const ref of decision.evidence_refs){if(!supports.has(ref)||supports.get(ref)[axis]!==decision.value)fail('轴决议与具体正片/制作证据不符');}
  // undefined does not assess this axis; explicit unknown is an unresolved assessment.
  for(const supported of supports.values())if(supported[axis]!==undefined&&supported[axis]!==decision.value)fail('同作品有效证据存在未解决的未知或冲突');values[axis]=decision.value;
 }
 return {values,evidence};
}
function classifySingleWork(row,registry=CLASSIFICATION_REGISTRY){
 const registryVersion=nonempty(registry?.version)?registry.version:'invalid-registry',result=base(registryVersion);
 try{
  if(!object(registry)||!Array.isArray(registry.records)||!nonempty(registry.version))fail('分类登记表格式无效');
  // The empty product registry is intentional; never synthesize membership from source text.
  if(registry.records.length===0){result.reasons=['尚未登记可核实的AI/制作/正片分类证据'];return result;}
  const subject=subjectFor(row,registryVersion),candidates=registry.records.filter(record=>sameSubject(record?.subject,subject));
  if(candidates.length===0){result.reasons=['未找到与作品、语言、媒体版本及原片入口完全对应的分类证据'];return result;}
  if(candidates.length!==1)fail('同一媒体版本存在多个活动分类决议，需先解决冲突');
  const record=candidates[0],{values,evidence}=confirmedAxes(record,subject);Object.assign(result,values,{production_label:LABELS.production_method[values.production_method],visual_label:LABELS.visual_medium[values.visual_medium],orientation_label:LABELS.orientation[values.orientation],narrative_label:LABELS.narrative_kind[values.narrative_kind],evidence,verified_at:record.verified_at});
  const ai=values.production_method==='ai_generated_core_visuals',human=values.visual_medium==='photoreal_human_style',story=values.narrative_kind==='narrative_drama';
  if(ai&&human&&story&&values.orientation==='portrait'){result.category='ai_portrait';result.main_eligible=true;result.reasons=['已核AI核心画面、真人风格、竖屏与叙事正片；仅适用于登记的媒体版本和审阅范围'];}
  else if(ai&&values.visual_medium==='animation'&&story){result.category='ai_animation';result.reasons=['已核AI动画叙事正片；不属于AI真人竖屏主榜'];}
  else if(values.production_method==='conventional_filmed'&&human&&story){result.category='conventional';result.reasons=['已核实拍真人叙事正片；不属于AI生成真人主榜'];}
  else if(ai&&human&&story&&['landscape','square','mixed'].includes(values.orientation)){result.category='other';result.reasons=['已核AI真人叙事正片，画幅为'+LABELS.orientation[values.orientation]+'，不符合竖屏主榜'];}
  else if(values.narrative_kind==='non_narrative'){result.category='other';result.reasons=['已核内容不是叙事正片，不符合短剧主榜条件'];}
  else {result.reasons=AXES.filter(axis=>values[axis]==='unknown').map(axis=>LABELS[axis].unknown);if(!result.reasons.length)result.reasons=['四轴组合未满足主榜或已定义分类条件'];}
  result.label=LABELS.category[result.category];return result;
 }catch(error){return base(registryVersion,['分类保持待确认：'+String(error?.message||error)]);}
}
export function classifyWork(row,registry=CLASSIFICATION_REGISTRY){
 if(row?.platform!=='sceneweaver'||row?.counter?.semantic_version!=='sceneweaver.publication.viewCount.series-sum-v1')return classifySingleWork(row,registry);
 const result=base(registry?.version||'invalid-registry'),members=row.source_fields?.episode_counters;
 if(!Array.isArray(members)||!members.length||members.length!==row.episodes||new Set(members.map(m=>m.publication_id)).size!==members.length){result.reasons=['系列声明成员不完整，不能确认整剧分类'];return result;}
 const classified=members.map(m=>{const url='https://www.sceneweaver.ai/watch/'+m.publication_id;const publication={id:'sceneweaver:'+row.language+':'+m.publication_id,platform:'sceneweaver',language:row.language,work_id:m.publication_id,original_title:m.publication_title,source_fields:{classification_subject:{media_version:m.media_version,entry_url:url,edition:'public_release_unspecified'}},entry:row.entry?.status==='verified'?{status:'verified',url,verification_version:row.entry.verification_version}:null};return {publication_id:m.publication_id,episode_number:m.episode_number,classification:classifySingleWork(publication,registry)};});
 const eligible=classified.filter(m=>m.classification.main_eligible).length,pending=classified.filter(m=>m.classification.category==='pending').length,categories=new Set(classified.map(m=>m.classification.category));
 result.series_scope={declared_count:members.length,verified_main_count:eligible,pending_count:pending,members:classified.map(m=>({publication_id:m.publication_id,episode_number:m.episode_number,category:m.classification.category}))};
 result.evidence=[...new Map(classified.flatMap(m=>m.classification.evidence).map(e=>[e.id,e])).values()];
 if(categories.size===1&&!categories.has('pending')){const c=classified[0].classification;Object.assign(result,c,{evidence:result.evidence,series_scope:result.series_scope,verified_at:classified.map(m=>m.classification.verified_at).sort().at(-1),reasons:['本次声明的'+members.length+'集均有精确媒体版本四轴证据；采用登记的抽样审阅范围，未表示完整观片']});}
 else result.reasons=['当前'+eligible+'/'+members.length+'集已核为AI真人竖屏，'+pending+'集待核；逐集条件齐备后整剧才进入主榜'];
 return result;
}
export function classifyCohort(rows,content='all',registry=CLASSIFICATION_REGISTRY){
 if(!Array.isArray(rows))throw new TypeError('分类范围必须是完整行数组');if(!CONTENT_FILTERS.includes(content))throw new TypeError('未知内容筛选');
 const classified=rows.map(row=>({...row,classification:classifyWork(row,registry)})),counts={total:classified.length,ai_portrait:0,ai_animation:0,conventional:0,pending:0,other:0,ai_live_action:0,portrait_confirmed:0,main_eligible:0};
 for(const {classification:c} of classified){counts[c.category]++;if(c.production_method==='ai_generated_core_visuals'&&c.visual_medium==='photoreal_human_style'&&c.narrative_kind==='narrative_drama')counts.ai_live_action++;if(c.orientation==='portrait')counts.portrait_confirmed++;if(c.main_eligible)counts.main_eligible++;}
 return {rows:classified,selected:content==='all'?classified:classified.filter(row=>row.classification.category===content),counts,policy_version:CLASSIFICATION_POLICY.version,registry_version:nonempty(registry?.version)?registry.version:'invalid-registry',content_filter:content};
}

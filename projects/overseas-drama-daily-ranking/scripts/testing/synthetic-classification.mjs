// SYNTHETIC ONLY. No real URL, source assertion, video, or classification membership.
import {CLASSIFICATION_POLICY} from '../../app/lib/content-classification.mjs';
export const SYNTHETIC_FIXTURE_ONLY=true;
const clone=structuredClone,observed='2026-10-15T00:00:00.000Z',verified='2026-10-15T00:01:00.000Z';
export function makeSyntheticRow(index=1,options={}){
 const platform=options.platform||'synthetic',language=options.language||'en',work_id=options.work_id||'synthetic-work-'+index,id=platform+':'+language+':'+work_id,url='https://synthetic.invalid/watch/'+encodeURIComponent(work_id);
 return {id,platform,language,work_id,original_title:'SYNTHETIC acceptance drama '+index,rank_eligible:true,source_read_at:observed,counter:{field:'viewCount',value:1000-index,precision:'public_integer',semantic_version:'synthetic.counter-v1'},source_fields:{fixture:'SYNTHETIC ONLY',classification_subject:{media_version:'synthetic-media-v1:'+work_id,entry_url:url,edition:options.edition||'original'}},entry:{status:'verified',url,verification_version:'synthetic-entry-v1',playback_verified:false}};
}
export function makeSyntheticGeometry(orientation='portrait'){
 const size=orientation==='landscape'?{width:1920,height:1080}:orientation==='square'?{width:1080,height:1080}:{width:1080,height:1920};
 if(orientation==='unknown')return {...makeSyntheticGeometry('landscape'),effective:{width:600,height:1000},composition:'embedded_portrait'};
 return {metadata_status:'available',encoded:{...size,rotation_degrees:0,sar_num:1,sar_den:1},metadata:{field_path:'SYNTHETIC.normal_display.metadata',content_sha256:'a'.repeat(64),observed_at:observed},display:clone(size),effective:clone(size),player:clone(size),composition:'native_frame',css_crop:false};
}
export function makeSyntheticRecord(row,options={}){
 const binding=row.source_fields?.classification_subject||row.classification_subject,subject={id:row.id,platform:row.platform,work_id:row.work_id,language:row.language,original_title:row.original_title,media_version:binding.media_version,entry_url:binding.entry_url,edition:binding.edition},production=options.production_method||'ai_generated_core_visuals',visual=options.visual_medium||'photoreal_human_style',orientation=options.orientation||'portrait',narrative=options.narrative_kind||'narrative_drama';
 const common={schema_version:'classification-evidence-v1',status:'confirmed',subject:clone(subject),source_url:binding.entry_url,locator:'SYNTHETIC.work_metadata',excerpt:'SYNTHETIC fixture only; never an actual source assertion',content_sha256:'b'.repeat(64),observed_at:observed,verified_at:verified,verified_by:'SYNTHETIC_REVIEWER',scope:'exact_work_version'};
 const productionEvidence={...clone(common),id:'synthetic-production-'+row.work_id,kind:'production_statement',source_kind:'verified_original_creator',statement_subject:'core_visual_production',production_method:production,publisher_identity:{publisher_id:'SYNTHETIC_CREATOR',source_url:'https://synthetic.invalid/creator',locator:'SYNTHETIC.creator_credit',excerpt:'SYNTHETIC original publisher identity mapping',content_sha256:'c'.repeat(64),observed_at:observed}};
 const sample=which=>({start_seconds:10,end_seconds:20,frame_sha256:'d'.repeat(64),review_sha256:'e'.repeat(64),visual_medium:visual==='unknown'?'photoreal_human_style':visual,narrative_kind:narrative==='unknown'?'narrative_drama':narrative,visual_basis:'SYNTHETIC actual story frames review',narrative_basis:'SYNTHETIC character conflict and narrative scene review',geometry:makeSyntheticGeometry(which)});
 const playback={...clone(common),id:'synthetic-playback-'+row.work_id,kind:'official_playback_review',source_kind:'official_player',review_scope:'actual_main_program',playback:{entry_url:binding.entry_url,media_version:binding.media_version,edition:binding.edition,samples:orientation==='mixed'?[sample('portrait'),{...sample('landscape'),start_seconds:30,end_seconds:40}]:[sample(orientation)]}};
 const decision=(value,ref)=>({value,status:value==='unknown'?'unknown':'confirmed',evidence_refs:value==='unknown'?[]:[ref]});
 return {schema_version:'classification-record-v1',id:'synthetic-classification-'+row.work_id,policy_version:CLASSIFICATION_POLICY.version,status:'confirmed',subject,verified_at:'2026-10-15T00:02:00.000Z',verified_by:'SYNTHETIC_REVIEWER',supersedes_ref:null,decisions:{production_method:decision(production,productionEvidence.id),visual_medium:decision(visual,playback.id),orientation:decision(orientation,playback.id),narrative_kind:decision(narrative,playback.id)},evidence:[...(production==='unknown'?[]:[productionEvidence]),playback]};
}
export function makeSyntheticRegistry(records=[]){return {version:'synthetic-classification-fixtures-v1',records:clone(records)};}


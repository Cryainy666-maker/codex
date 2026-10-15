// Synthetic evidence only. These checks do not add real works or source observations.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {classifyWork,CLASSIFICATION_POLICY} from '../app/lib/content-classification.mjs';
import {makeSyntheticRow,makeSyntheticRecord,makeSyntheticRegistry} from './testing/synthetic-classification.mjs';
const row=makeSyntheticRow(1313),checks=[];
function fixture(kinds=['unknown'],visual='animation'){
 const record=makeSyntheticRecord(row,{visual_medium:visual,narrative_kind:'unknown'});
 const evidence=record.evidence.find(e=>e.kind==='official_playback_review'),template=evidence.playback.samples[0];
 evidence.schema_version=CLASSIFICATION_POLICY.sampled_evidence_schema;evidence.review_method='sampled_frames';
 Object.assign(evidence.playback,{duration_seconds:60,audio_language:'unknown',media_reference:{url:'https://synthetic.invalid/media/test.mp4',sha256:createHash('sha256').update('https://synthetic.invalid/media/test.mp4').digest('hex'),hash_kind:'url_string_sha256'}});
 evidence.playback.samples=kinds.map((kind,index)=>{const sample={...structuredClone(template),at_seconds:index+1,narrative_kind:kind,narrative_basis:kind==='unknown'?'SYNTHETIC: genre labels and one frame do not establish narrative scope':template.narrative_basis};delete sample.start_seconds;delete sample.end_seconds;return sample;});
 return {record,evidence};
}
function classify(record){return classifyWork(row,makeSyntheticRegistry([record]));}
function check(name,fn){try{fn();checks.push({name,passed:true});}catch(error){checks.push({name,passed:false,error:error.stack});}}
check('unknown narrative retains confirmed animation, portrait and AI production',()=>{const c=classify(fixture().record);assert.equal(c.category,'pending');assert.equal(c.main_eligible,false);assert.equal(c.production_method,'ai_generated_core_visuals');assert.equal(c.visual_medium,'animation');assert.equal(c.orientation,'portrait');assert.equal(c.narrative_kind,'unknown');assert.ok(c.reasons.includes('叙事范围待核'));});
check('drama plus unknown cannot aggregate into a narrative positive',()=>{const {record}=fixture(['narrative_drama','unknown'],'photoreal_human_style');const c=classify(record);assert.equal(c.visual_medium,'photoreal_human_style');assert.equal(c.narrative_kind,'unknown');assert.equal(c.main_eligible,false);});
check('explicit negative remains negative when another sample is unknown',()=>{const {record,evidence}=fixture(['non_narrative','unknown']);record.decisions.narrative_kind={value:'non_narrative',status:'confirmed',evidence_refs:[evidence.id]};const c=classify(record);assert.equal(c.narrative_kind,'non_narrative');assert.equal(c.category,'other');assert.equal(c.main_eligible,false);});
check('unknown playback cannot support a fabricated known narrative decision',()=>{const {record,evidence}=fixture(['unknown'],'photoreal_human_style');record.decisions.narrative_kind={value:'narrative_drama',status:'confirmed',evidence_refs:[evidence.id]};const c=classify(record);assert.equal(c.main_eligible,false);assert.ok(c.reasons.some(r=>r.includes('轴决议与具体正片/制作证据不符')));});
check('unknown decision must not attach a known evidence reference',()=>{const {record,evidence}=fixture();record.decisions.narrative_kind.evidence_refs=[evidence.id];assert.ok(classify(record).reasons.some(r=>r.includes('未知轴不得伪装')));});
check('legacy reviewed intervals still refuse unknown sample narratives',()=>{const record=makeSyntheticRecord(row,{narrative_kind:'unknown'});record.evidence.find(e=>e.kind==='official_playback_review').playback.samples[0].narrative_kind='unknown';assert.ok(classify(record).reasons.some(r=>r.includes('播放样本缺少')));});
check('complete sampled photoreal positive keeps all four gates',()=>{const {record,evidence}=fixture(['narrative_drama'],'photoreal_human_style');record.decisions.narrative_kind={value:'narrative_drama',status:'confirmed',evidence_refs:[evidence.id]};assert.equal(classify(record).main_eligible,true);});
console.log(JSON.stringify({checks:checks.length,passed:checks.filter(c=>c.passed).length,source_http:0,scope:'synthetic sampled narrative unknown regression',results:checks},null,2));if(checks.some(c=>!c.passed))process.exitCode=1;

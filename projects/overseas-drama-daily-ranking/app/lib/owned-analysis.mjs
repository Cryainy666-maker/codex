import {sourceById} from './source-registry.mjs';
import {COMPANY_EVIDENCE} from './source-evidence.mjs';
export const ANALYSIS_VERSION='official-evidence-rules-v2';
const rules=[
 {kind:'conflict',label:'背叛或关系破裂线索',pattern:/\b(?:betray(?:ed|al)?|cheat(?:ing|ed)?|unfaithful|divorce)\b|背叛|出轨|离婚/i,question:'这段关系受到什么影响，主角会如何回应？'},
 {kind:'conflict',label:'受辱或被贬低线索',pattern:/\b(?:humiliat\w*|bullied|mocked as|belittled)\b|羞辱|欺凌|贬低/i,question:'主角如何面对这种处境，是否会出现反击？'},
 {kind:'conflict',label:'复仇或反击线索',pattern:/\b(?:revenge|vengeance|retaliat\w*)\b|复仇|报复/i,question:'原文所提复仇的目标、代价和结果还需怎样核对？'},
 {kind:'conflict',label:'强迫与权力冲突',pattern:/\b(?:forced to|blackmail\w*|kidnap\w*|coerced|against her will)\b|强迫|绑架|勒索/i,question:'主角如何摆脱控制，是否有反制筹码？'},
 {kind:'hook',label:'身份线索',pattern:/\b(?:hidden identity|secret identity|true identity|secretly (?:a|the)|disguised as)\b|隐藏身份|真实身份|隐瞒身份/i,question:'原文中的身份信息是否隐瞒，何时会被其他角色知晓？'},
 {kind:'hook',label:'身份冒充线索',pattern:/\b(?:impostor|impersonat\w*)\b|冒充|假冒/i,question:'谁冒充了谁，身份错认的证据和后果是什么？'},
 {kind:'hook',label:'重生或第二次机会线索',pattern:/\b(?:reborn|reincarnat\w*|second chance|back in time)\b|重生|再活一次|穿越/i,question:'原文中的再次机会是否改变了关键选择？'},
 {kind:'hook',label:'孩子或重逢线索',pattern:/\b(?:secret baby|secret child|twins|triplets|reunites? with)\b|秘密孩子|双胞胎|三胞胎|重逢/i,question:'这条孩子或重逢线索后续如何发展？'},
 {kind:'hook',label:'隐藏实力线索',pattern:/\bsecretly holds\b[^.!?]{0,90}\b(?:talent|power|ability)\b/i,question:'这项能力如何被使用，是否有代价或限制？'},
 {kind:'conflict',label:'阴谋或压迫线索',pattern:/\b(?:conspirac(?:y|ies)|tyranny|oppress\w*)\b|阴谋|压迫/i,question:'阴谋或压迫来自谁，主角的应对是否有明确证据？'},
 {kind:'hook',label:'归来线索',pattern:/\b(?:crawls back to|returns? to (?:the|his|her) (?:mortal realm|hometown|family))\b/i,question:'归来的目的和阻力是什么，原片如何交代？'},
 {kind:'hook',label:'意外事件线索',pattern:/\blightning strikes\b/i,question:'这场意外是否改变了主角处境？'}
];
function officialEvidence(row){try{const source=sourceById(row.platform),url=new URL(row.source_url);return source?.hosts.includes(url.hostname)&&url.protocol==='https:'&&!url.username&&!url.password&&!url.port;}catch{return false;}}
function quotedSentence(synopsis,match){const start=match.index;let left=Math.max(synopsis.lastIndexOf('. ',start),synopsis.lastIndexOf('! ',start),synopsis.lastIndexOf('? ',start),synopsis.lastIndexOf('。',start));left=left<0?0:left+1;const after=synopsis.slice(start),end=after.search(/[.!?。！？](?:\s|$)/);const right=end<0?synopsis.length:start+end+1;return synopsis.slice(left,right).trim().slice(0,650);}
export function analyzeWork(row){
 const synopsis=typeof row.synopsis==='string'?row.synopsis.trim():'',supported=officialEvidence(row)&&synopsis.length>=30;
 const basis={platform:row.platform,work_id:row.work_id,language:row.language,source_url:row.source_url,evidence_id:row.evidence_id||null,evidence_scope:row.evidence_scope||'official_synopsis',observed_at:row.evidence_observed_at||null,rule_version:ANALYSIS_VERSION};
 const findings=[];
 if(supported)for(const rule of rules){const match=rule.pattern.exec(synopsis);if(!match)continue;const preceding=synopsis.slice(Math.max(0,match.index-24),match.index);if(/\b(?:not|never|without|isn't|wasn't|didn't)\s+(?:\w+\s+){0,3}$|没有.{0,4}$|并非.{0,4}$|未曾.{0,4}$/i.test(preceding))continue;const quote=quotedSentence(synopsis,match);if(!quote.includes(match[0]))continue;findings.push({kind:rule.kind,label:rule.label,assessment:'官方简介中的题材线索，实际剧情需观看核对',quote,source_url:row.source_url,field:'synopsis',question:rule.question});if(findings.length===3)break;}
 const growth=[];for(const [key,label]of[['growth_1h','近1小时'],['growth_24h','24小时'],['growth_168h','七天']]){const g=row[key];if(g?.value!==null&&Number.isFinite(g?.value)&&g.baseline_at&&Number.isFinite(g.window_hours))growth.push({label,value:g.value,baseline_at:g.baseline_at,current_at:row.source_read_at,actual_hours:g.window_hours,meaning:'同来源公开字段在两个有效观测时点的变化；不能据此判断完播、收入或增长原因'});}
 return {basis,status:supported?'has_official_synopsis':'insufficient',summary:supported?synopsis:null,findings,growth,tags:(row.tags||[]).map(label=>({label,source_url:row.source_url,field:'tags'})),question_scope:'简介线索与待验证问题，不是逐集观片结论',company:{platform:sourceById(row.platform)?.name||row.platform,platform_relations:COMPANY_EVIDENCE.filter(c=>c.platform===row.platform),producer:null,status:'制作公司待核验',reason:'发行平台或题材不能证明制作/出品公司'}};
}

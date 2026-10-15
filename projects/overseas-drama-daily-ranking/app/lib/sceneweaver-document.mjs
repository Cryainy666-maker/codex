import {flightData,findObjects} from './public-page-data.mjs';
import {sceneHash} from './sceneweaver-schema.mjs';
export const SCENE_DOCUMENT_FORMAT='public-html-caption-redacted-v1';
const MARKER='$REDACTED_CAPTION_CAPABILITY';
// The anonymous response's read capability never leaves memory. Preserve the
// original response hash and explicitly identify the separately hashed copy.
export async function redactSceneDocument(record){
 const tokens=[...new Set(findObjects(flightData(record.html),v=>Object.hasOwn(v,'captionToken')).map(v=>v.captionToken).filter(v=>typeof v==='string'&&v&&v!=='$undefined'))];
 let html=record.html,replacements=0;
 for(const token of tokens){
  if(token.length<8)throw new Error('公开字幕能力字段的格式改变；不保存未知敏感值');
  const variants=new Set([token]);let escaped=token;for(let n=0;n<3;n++){escaped=JSON.stringify(escaped).slice(1,-1);variants.add(escaped);}
  for(const variant of [...variants].sort((a,b)=>b.length-a.length)){const parts=html.split(variant);replacements+=parts.length-1;html=parts.join(MARKER);}
  if([...variants].some(v=>html.includes(v)))throw new Error('字幕能力字段未完整脱敏');
 }
 return {html,trace:structuredClone(record.trace),archive:{format:SCENE_DOCUMENT_FORMAT,original_bytes:record.trace.bytes,original_sha256:record.trace.response_sha256,redacted_bytes:new TextEncoder().encode(html).length,redacted_sha256:await sceneHash(html),redaction_fields:tokens.length?['captionToken']:[],replacement_count:replacements,original_body_retained:false}};
}

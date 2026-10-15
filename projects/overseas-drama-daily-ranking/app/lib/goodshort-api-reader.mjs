import {GOODSHORT_API,goodshortPayload,goodshortQueryHash} from './goodshort-api-schema.mjs';
const digest=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(v=>v.toString(16).padStart(2,'0')).join('');

/** Anonymous, read-only request used by the official site's public catalogue. */
export async function readGoodshortApiPage(page,{fetcher=fetch,clock=Date.now,timeout=8000}={}){
 const payload=goodshortPayload(page),body=JSON.stringify(payload),query_hash=await goodshortQueryHash(),request_body_sha256=await digest(new TextEncoder().encode(body));
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),Math.min(20000,Math.max(1000,timeout)));
 const request_started_at=new Date(clock()).toISOString();
 try{
  const response=await fetcher(GOODSHORT_API.url,{method:'POST',redirect:'manual',credentials:'omit',headers:{Accept:'application/json','Content-Type':'application/json'},body,signal:controller.signal});
  const response_headers_received_at=new Date(clock()).toISOString();
  if(response.status!==200){const error=new Error('官网公开列表读取失败（HTTP '+response.status+'）');error.http_status=response.status;error.retry_after=response.headers.get('retry-after');await response.body?.cancel().catch(()=>{});throw error;}
  if(!/application\/json/i.test(response.headers.get('content-type')||'')){await response.body?.cancel().catch(()=>{});throw new Error('官网公开列表返回非JSON内容');}
  const chunks=[];let size=0;
  const reader=response.body.getReader();
  while(true){const part=await reader.read();if(part.done)break;size+=part.value.byteLength;if(size>5000000){await reader.cancel();throw new Error('官网公开列表正文超过5MB上限');}chunks.push(part.value);}
  const bytes=new Uint8Array(size);let offset=0;for(const part of chunks){bytes.set(part,offset);offset+=part.byteLength;}
  const response_completed_at=new Date(clock()).toISOString(),response_sha256=await digest(bytes);
  let json;try{json=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));}catch{throw new Error('官网公开列表JSON不完整或编码无效');}
  return {json,trace:{source_url:GOODSHORT_API.url,request_method:'POST',request_payload:payload,request_body_sha256,query_hash,request_started_at,response_headers_received_at,response_completed_at,response_sha256,http_date:response.headers.get('date'),statistics_updated_at:null,bytes:size}};
 }finally{clearTimeout(timer);}
}

import {encodeBounded,decodeBounded,inspectBoundedHeader,LIMITS} from './frozen-component/bounded-json.mjs';
const json=value=>JSON.stringify(value),bytes=value=>new TextEncoder().encode(json(value));
const sha=async value=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',value))].map(x=>x.toString(16).padStart(2,'0')).join('');
function verify(condition,message){if(!condition)throw Error(message);}
export default {async fetch(request){
 if(new URL(request.url).pathname!=='/codec-check')return new Response('not found',{status:404});
 const start=Date.now();try{
  const environment={process_type:typeof process,Buffer_type:typeof Buffer,crypto_subtle_digest:typeof globalThis.crypto?.subtle?.digest,CompressionStream_type:typeof globalThis.CompressionStream,DecompressionStream_type:typeof globalThis.DecompressionStream,navigator_userAgent:globalThis.navigator?.userAgent??null};
  verify(environment.process_type==='undefined'&&environment.Buffer_type==='undefined','Unexpected Node globals in Worker isolate');verify(environment.crypto_subtle_digest==='function','Web Crypto missing');verify(environment.CompressionStream_type==='function'&&environment.DecompressionStream_type==='function','Web gzip streams missing');
  const at=Date.parse('2026-10-15T12:00:00Z');
  const rows=Array.from({length:3000},(_,i)=>({
   id:'dramabox:'+(i%3===0?'es':'en')+':'+(42090000000+i),work_id:String(42090000000+i),platform:'dramabox',original_title:'Independent Worker Synthetic Story '+String(i).padStart(4,'0'),language:i%3===0?'es':'en',
   synopsis:Array.from({length:26},(_,j)=>'Scene '+i+'-'+j+' presents an offline synthetic story clue; no source page or media has been requested.').join(' '),
   tags:['synthetic','independent-worker-'+(i%41),'中文测试😀'],source_url:'https://www.dramabox.com/video/'+(42090000000+i),
   counter:{field:'viewCount',precision:'public_integer',semantic_version:'dramabox.viewCount.work-detail-public-v1',growth_supported:true,value:1000000+i*37,raw_display:String(1000000+i*37)},
   source_read_at:new Date(at-i*100).toISOString(),entry_metadata:{actual_href:'https://www.dramabox.com/episode/'+(42090000000+i)+'-episode-1',first_episode:1}
  }));
  const value={version:9,platform:'dramabox',id:'independent-worker-fixture',rows,proof:{synthetic:true,source_requests:0}},inputBytes=bytes(value),inputHash=await sha(inputBytes);verify(inputBytes.length>3*1024*1024,'Expected several MiB full3000-row fixture');
  const encoded=await encodeBounded('own:content-index:dramabox:independent-worker',value,{inlineBytes:0,compress:true}),records=new Map(encoded.records.map(record=>[record.key,record.value]));
  const gzip=encoded.records.filter(record=>record.value.encoding==='gzip'),identity=encoded.records.filter(record=>record.value.encoding==='identity');verify(gzip.length>0,'No gzip leaf actually produced');
  let readCalls=0,maxReadKeys=0,totalRequestedKeys=0;const loadMany=async keys=>{readCalls++;maxReadKeys=Math.max(maxReadKeys,keys.length);totalRequestedKeys+=keys.length;verify(keys.length<=64,'Codec callback exceeded64keys');return new Map(keys.filter(key=>records.has(key)).map(key=>[key,records.get(key)]));};
  const header=await inspectBoundedHeader('own:content-index:dramabox:independent-worker',encoded.value);verify(header.body_verified===false,'Header overclaimed body verification');
  const decoded=await decodeBounded('own:content-index:dramabox:independent-worker',encoded.value,loadMany),outputHash=await sha(bytes(decoded));verify(outputHash===inputHash,'Worker codec changed logical JSON');verify(decoded.rows.length===3000,'Worker codec truncated cohort');
  for(let i=0;i<3000;i++){verify(decoded.rows[i].id===rows[i].id,'Identity changed');verify(decoded.rows[i].counter.value===rows[i].counter.value,'Counter changed');verify(decoded.rows[i].source_read_at===rows[i].source_read_at,'Clock changed');verify(decoded.rows[i].entry_metadata.actual_href===rows[i].entry_metadata.actual_href,'Entry reference changed');}
  const maxPhysical=Math.max(bytes(encoded.value).length,...encoded.records.map(record=>bytes(record.value).length));verify(maxPhysical<LIMITS.physicalBytes,'Physical record exceeded bound');verify(readCalls>1&&maxReadKeys>1,'Layered multi-key read not exercised');
  const result={passed:true,environment,execution:'Actual local workerd Worker ESModule, Web-only codec and core; not Node global or D1 proxy',cohort_count:3000,logical_JSON_bytes:inputBytes.length,input_SHA256:inputHash,decoded_SHA256:outputHash,physical_records:encoded.records.length,gzip_leaf_count:gzip.length,identity_leaf_count:identity.length,compressed_paths_actual:true,loadMany_calls:readCalls,max_loadMany_keys:maxReadKeys,total_requested_keys:totalRequestedKeys,max_physical_JSON_bytes:maxPhysical,all_identity_counter_clock_entry_refs_equal:true,elapsed_Wall_ms:Date.now()-start,external_source_requests:0,cloud:false,cloud_CPU_budget_verified:false};
  return new Response(json(result),{headers:{'Content-Type':'application/json'}});
 }catch(error){return new Response(json({passed:false,message:error.message,stack:error.stack,elapsed_Wall_ms:Date.now()-start}),{status:500,headers:{'Content-Type':'application/json'}});}
}};

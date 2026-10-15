// Independent codec review: self-owned synthetic input, SQLite memory only.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {gzipSync} from 'node:zlib';
import {DatabaseSync} from 'node:sqlite';
import {createStrictD1Binding} from '../strict-d1-binding.mjs';
import {encodeBounded,decodeBounded,inspectBoundedHeader,chunkPrefixFor,LIMITS} from './frozen-component/bounded-json.mjs';
import {decodeBoundedSync,inspectBoundedHeaderSync,chunkPrefixForSync} from './frozen-component/bounded-json-node.mjs';
const root=path.dirname(fileURLToPath(import.meta.url)),tests=[];
globalThis.fetch=async()=>{throw Error('Network forbidden in independent codec review');};
const hash=bytes=>createHash('sha256').update(bytes).digest('hex'),jbytes=value=>Buffer.from(JSON.stringify(value));
const seal=body=>({...body,hash:hash(jbytes(body)),bytes:jbytes(body).length});
const unseal=record=>Object.fromEntries(Object.entries(record).filter(([key])=>!['hash','bytes'].includes(key)));
const refFor=(namespace,record)=>({key:namespace+record.kind+':'+record.hash,hash:record.hash,bytes:record.bytes,logical_bytes:record.logical_bytes});
const mapFor=encoded=>new Map(encoded.records.map(({key,value})=>[key,value]));
const loader=map=>keys=>new Map(keys.filter(key=>map.has(key)).map(key=>[key,map.get(key)]));
const readBoth=async(key,value,map)=>{const a=await decodeBounded(key,value,loader(map)),b=decodeBoundedSync(key,value,loader(map));assert.equal(hash(jbytes(a)),hash(jbytes(b)));return a;};
async function rejectedBoth(key,value,map,match){await assert.rejects(()=>decodeBounded(key,value,loader(map)),match);assert.throws(()=>decodeBoundedSync(key,value,loader(map)),match);}
function rootFor(key,ref,logical,logicalDepth=0,selectors={}){
 const keyHash=hash(jbytes(key)),namespace='own:chunk9:'+keyHash+':';
 return seal({storage_version:9,storage_encoding:'bounded-json-v1',logical_key_hash:keyHash,namespace,logical_bytes:logical.length,logical_sha256:hash(logical),logical_depth:logicalDepth,root_ref:ref,selectors_sha256:hash(jbytes(selectors)),...selectors});
}
function leafFor(key,logical,{encoding='identity',data=logical,declared=logical.length}={}){
 const namespace=chunkPrefixForSync(key),leaf=seal({storage_version:9,storage_encoding:'bounded-json-chunk-v1',kind:'leaf',encoding,logical_bytes:declared,logical_sha256:hash(logical),data:Buffer.from(data).toString('base64')});
 return {leaf,ref:refFor(namespace,leaf),namespace};
}
async function check(name,fn){const at=performance.now();try{tests.push({name,status:'passed',...(await fn()),elapsed_ms:performance.now()-at});console.log(JSON.stringify({passed:name}));}catch(error){tests.push({name,status:'failed',message:error.stack,elapsed_ms:performance.now()-at});throw error;}}
let manifest;
try{
 await check('Frozen copied modules match author manifest (not author tests)',async()=>{
  manifest=JSON.parse(await fs.readFile(path.join(root,'frozen-component/component-manifest.json'),'utf8'));
  const checked=[];for(const name of ['bounded-json-core.mjs','bounded-json.mjs','bounded-json-node.mjs','README.md']){const bytes=await fs.readFile(path.join(root,'frozen-component',name)),expected=manifest.files.find(file=>file.path===name);assert.equal(bytes.length,expected.bytes);assert.equal(hash(bytes),expected.sha256);checked.push({path:name,sha256:hash(bytes)});}
  return {checked};
 });
 await check('Legacy, forced protocol wrapping and JSON serialization semantics',async()=>{
  const value={arr:[undefined,NaN,-0,null,'line\n\u0000'],omit:undefined,finite:23.5,flag:false};
  const expected=JSON.parse(JSON.stringify(value));assert.deepEqual(await readBoth('legacy',value,new Map()),expected);
  const collision={storage_version:9,storage_encoding:'bounded-json-v1',value:'this is logical content'};
  const encoded=await encodeBounded('collision',collision);assert.ok(encoded.records.length>0);assert.deepEqual(await readBoth('collision',encoded.value,mapFor(encoded)),collision);
  await assert.rejects(()=>encodeBounded('cyclic',(()=>{const v={};v.v=v;return v;})()),/not JSON serializable/);
  await assert.rejects(()=>encodeBounded('bigint',1n),/not JSON serializable/);
  return {legacy_preserved:true,logical_protocol_marker_wrapped:true};
 });
 await check('Odd Unicode properties/strings and distinct logical-key namespaces',async()=>{
  const keys=['\ud800','\ud801','\ufffd','a\u0301','á','\0','中文😀','__proto__','constructor','prototype','\u2028\u2029'];
  const namespaces=await Promise.all(keys.map(key=>chunkPrefixFor(key)));assert.equal(new Set(namespaces).size,keys.length);for(let i=0;i<keys.length;i++)assert.equal(namespaces[i],chunkPrefixForSync(keys[i]));
  const value=Object.fromEntries(keys.map((key,i)=>[key,{text:key+'\udfff\n\t"\\',index:i}]));value['超长😀'.repeat(12000)]='长键完整保留';
  const key='own:test:\ud800\0😀',encoded=await encodeBounded(key,value,{inlineBytes:0,compress:false}),decoded=await readBoth(key,encoded.value,mapFor(encoded));
  assert.equal(JSON.stringify(decoded),JSON.stringify(value));assert.equal(Object.hasOwn(decoded,'__proto__'),true);assert.equal({}.text,undefined);
  return {logical_keys:keys.length,distinct_namespaces:keys.length,physical_records:encoded.records.length,prototype_unchanged:true};
 });
 await check('Valid gzip data roundtrips via async and sync paths',async()=>{
  const value={platform:'dramabox',payload:Array.from({length:1800},(_,i)=>({id:i,text:'free offline codec test '+(i%41)}))};
  const encoded=await encodeBounded('gzip-positive',value,{inlineBytes:0}),gzipLeaves=encoded.records.filter(record=>record.value.encoding==='gzip').length;
  assert.ok(gzipLeaves>0);assert.deepEqual(await readBoth('gzip-positive',encoded.value,mapFor(encoded)),value);
  return {gzip_leaves:gzipLeaves,physical_records:encoded.records.length};
 });
 await check('Exactly32MiB logical bytes encode/decode on both paths; larger legacy/new values refuse',async()=>{
  const value='x'.repeat(LIMITS.logicalBytes-2),key='exact32MiB',encoded=await encodeBounded(key,value,{inlineBytes:0,compress:false});
  assert.equal(jbytes(value).length,33554432);assert.equal(encoded.value.logical_bytes,33554432);
  const decoded=await readBoth(key,encoded.value,mapFor(encoded));assert.equal(decoded.length,value.length);assert.equal(hash(jbytes(decoded)),hash(jbytes(value)));
  const tooLarge=value+'x';await assert.rejects(()=>encodeBounded('over32MiB',tooLarge),/logical byte limit/);await rejectedBoth('legacy-over32',tooLarge,new Map(),/logical byte limit/);
  return {accepted_logical_bytes:33554432,rejected_logical_bytes:33554433,unique_records:encoded.records.length,max_physical_JSON_bytes:Math.max(jbytes(encoded.value).length,...encoded.records.map(record=>jbytes(record.value).length))};
 });
 await check('JSON container depth64 accepts; depth65 refuses new and legacy inputs',async()=>{
  const nested=depth=>{let value='[braces inside string]';for(let i=0;i<depth;i++)value={n:value};return value;};
  const value=nested(64),encoded=await encodeBounded('depth64',value,{inlineBytes:0});assert.deepEqual(await readBoth('depth64',encoded.value,mapFor(encoded)),value);
  await assert.rejects(()=>encodeBounded('depth65',nested(65)),/JSON depth limit/);await rejectedBoth('depth65',nested(65),new Map(),/JSON depth limit/);
  return {accepted_depth:64,rejected_depth:65};
 });
 await check('Root logical key/namespace/hash binding and selector-body disagreement reject',async()=>{
  const key='root-bind',encoded=await encodeBounded(key,{platform:'dramabox',at_ms:10,payload:'real body'},{inlineBytes:0});
  const map=mapFor(encoded);await rejectedBoth('another-key',encoded.value,map,/logical key mismatch/);
  const hashBroken=structuredClone(encoded.value);hashBroken.platform='shortmax';await rejectedBoth(key,hashBroken,map,/byte length mismatch|root hash mismatch/);
  const mutated=unseal(encoded.value);mutated.platform='shortmax';mutated.selectors_sha256=hash(jbytes({platform:'shortmax',at_ms:10}));const resealed=seal(mutated);
  assert.equal((await inspectBoundedHeader(key,resealed)).body_verified,false);assert.equal(inspectBoundedHeaderSync(key,resealed).body_verified,false);
  await rejectedBoth(key,resealed,map,/selector\/body mismatch/);
  const wrongDepth=seal({...unseal(encoded.value),logical_depth:0});await rejectedBoth(key,wrongDepth,map,/JSON depth mismatch/);
  return {header_explicitly_not_body_verification:true,body_mismatch_refused:true};
 });
 await check('Missing chunk, cross namespace and physical corruption all reject',async()=>{
  const key='chunk-bind',encoded=await encodeBounded(key,{payload:'abcdef'.repeat(30000)},{inlineBytes:0,compress:false}),map=mapFor(encoded);
  const missing=new Map(map);missing.delete(encoded.value.root_ref.key);await rejectedBoth(key,encoded.value,missing,/missing chunk/);
  const cross=unseal(encoded.value);cross.root_ref={...cross.root_ref,key:chunkPrefixForSync('other-key')+cross.root_ref.key.slice(cross.namespace.length)};await rejectedBoth(key,seal(cross),map,/cross-namespace/);
  const changed=new Map(map),first=encoded.records.find(record=>record.value.kind==='leaf');changed.set(first.key,{...first.value,data:'AA=='});await rejectedBoth(key,encoded.value,changed,/record byte length mismatch|identity leaf length mismatch|chunk hash mismatch/);
  const unknown={...encoded.value,storage_version:10};await rejectedBoth(key,unknown,map,/unknown or damaged/);
  return {missing:true,cross_namespace:true,corruption:true,unknown_version:true};
 });
 await check('Canonical JSON duplicate-property and invalid UTF8 bodies reject despite valid hashes',async()=>{
  for(const [key,logical,match]of [['duplicate-keys',Buffer.from('{"x":1,"x":2}'),/not canonical/],['invalid-utf8',Buffer.from([0x22,0xc3,0x28,0x22]),/invalid UTF-8/]]){
   const {leaf,ref}=leafFor(key,logical),physicalRoot=rootFor(key,ref,logical,key==='duplicate-keys'?1:0);
   await rejectedBoth(key,physicalRoot,new Map([[ref.key,leaf]]),match);
  }
  return {cryptographic_hashes_valid:true,ambiguous_or_invalid_body_rejected:true};
 });
 await check('Corrupt gzip and bounded decompression bomb reject on both runtimes',async()=>{
  const raw=Buffer.from('"'+'a'.repeat(49998)+'"'),compressed=gzipSync(raw),key='inflate-bomb';
  const {leaf,ref}=leafFor(key,raw,{encoding:'gzip',data:compressed,declared:1024});
  const claimed=Buffer.from('"'+'x'.repeat(1022)+'"'),physicalRoot=rootFor(key,ref,claimed);
  await rejectedBoth(key,physicalRoot,new Map([[ref.key,leaf]]),/gzip decode failed|byte limit/);
  const valid=Buffer.from('{"ok":true}'),broken=gzipSync(valid);broken[broken.length-5]^=0xff;
  const c=leafFor('bad-gzip',valid,{encoding:'gzip',data:broken});await rejectedBoth('bad-gzip',rootFor('bad-gzip',c.ref,valid,1),new Map([[c.ref.key,c.leaf]]),/gzip decode failed/);
  const ratio=leafFor('ratio',raw,{encoding:'gzip',data:compressed,declared:49152});await rejectedBoth('ratio',rootFor('ratio',ratio.ref,Buffer.alloc(49152)),new Map([[ratio.ref.key,ratio.leaf]]),/expansion ratio/);
  return {actual_bomb_bytes:raw.length,declared_bomb_bytes:1024,compressed_bytes:compressed.length,actual_output_never_accepted:true};
 });
 await check('Noncanonical base64 and unavailable Web gzip decoder refuse explicitly',async()=>{
  const raw=Buffer.from('0'),key='base64',item=leafFor(key,raw),body=unseal(item.leaf);body.data='MB==';const invalid=seal(body),ref=refFor(item.namespace,invalid);
  await rejectedBoth(key,rootFor(key,ref,raw),new Map([[ref.key,invalid]]),/noncanonical base64/);
  const gzipRaw=Buffer.from('"gzip available to Node sync"'),gzip=leafFor('gzip-no-web',gzipRaw,{encoding:'gzip',data:gzipSync(gzipRaw)}),gzipRoot=rootFor('gzip-no-web',gzip.ref,gzipRaw),gzipMap=new Map([[gzip.ref.key,gzip.leaf]]),original=globalThis.DecompressionStream;
  try{globalThis.DecompressionStream=undefined;await assert.rejects(()=>decodeBounded('gzip-no-web',gzipRoot,loader(gzipMap)),/decompression unavailable/);}finally{globalThis.DecompressionStream=original;}
  assert.equal(decodeBoundedSync('gzip-no-web',gzipRoot,loader(gzipMap)),JSON.parse(gzipRaw));
  return {noncanonical_base64_rejected:true,Web_decoder_restored:true};
 });
 await check('Oversized Merkle record graph refuses before missing leaf fetch',async()=>{
  const key='record-cap',namespace=chunkPrefixForSync(key),map=new Map(),refs=[];
  for(let i=0;i<32768;i++){const digest=hash('unfetched-leaf-'+i);refs.push({key:namespace+'leaf:'+digest,hash:digest,bytes:300,logical_bytes:1});}
  const branches=[];for(let i=0;i<refs.length;i+=300){const parts=refs.slice(i,i+300),node=seal({storage_version:9,storage_encoding:'bounded-json-chunk-v1',kind:'concat',logical_bytes:parts.length,parts}),ref=refFor(namespace,node);assert.ok(jbytes(node).length<131072);map.set(ref.key,node);branches.push(ref);}
  const parent=seal({storage_version:9,storage_encoding:'bounded-json-chunk-v1',kind:'concat',logical_bytes:refs.length,parts:branches}),parentRef=refFor(namespace,parent);map.set(parentRef.key,parent);
  const logical=Buffer.from('"'+'x'.repeat(refs.length-2)+'"'),physicalRoot=rootFor(key,parentRef,logical);
  await rejectedBoth(key,physicalRoot,map,/record count limit/);
  return {referenced_leaf_count:refs.length,actual_loaded_branches:map.size,unfetched_leaf_data:false,rejected_before_missing_leaf_reads:true};
 });
 await check('Deep Merkle path refuses at independent graph bound',async()=>{
  const key='graph-depth',raw=Buffer.from('0'),item=leafFor(key,raw),map=new Map([[item.ref.key,item.leaf]]);let ref=item.ref;
  for(let i=0;i<258;i++){const node=seal({storage_version:9,storage_encoding:'bounded-json-chunk-v1',kind:'concat',logical_bytes:ref.logical_bytes+1,parts:[ref,item.ref]});ref=refFor(item.namespace,node);map.set(ref.key,node);}
  await rejectedBoth(key,rootFor(key,ref,Buffer.alloc(ref.logical_bytes)),map,/Merkle graph resource limit/);
  return {path_depth:258,allowed_path_depth:256};
 });
 await check('Structured32MiB >900keys: chunk SQL remains bounded; raw live_keys map explicitly refuses and keeps old root',async()=>{
  const count=350,empty=Object.fromEntries(Array.from({length:count},(_,i)=>['k'+String(i).padStart(4,'0'),'']));
  const payloadLength=Math.floor((LIMITS.logicalBytes-jbytes(empty).length)/count),value={};
  for(const name of Object.keys(empty))value[name]=name+'|'+ 'q'.repeat(payloadLength-name.length*2-2)+'|'+name;
  const last=Object.keys(value).at(-1);value[last]+='z'.repeat(LIMITS.logicalBytes-jbytes(value).length);assert.equal(jbytes(value).length,LIMITS.logicalBytes);
  const key='structural32MiB',encoded=await encodeBounded(key,value,{inlineBytes:0,compress:false});assert.ok(encoded.keys.length>900);
  const liveMap={live_keys:encoded.keys},mapBytes=jbytes(liveMap).length;assert.ok(mapBytes>=131072);
  const db=new DatabaseSync(':memory:');db.exec('CREATE TABLE ranking_state(key TEXT PRIMARY KEY,value TEXT NOT NULL)');const binding=createStrictD1Binding(db);
  try{
   const insert=binding.prepare('INSERT INTO ranking_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value');
   await insert.bind(key,JSON.stringify({old_success:true})).run();await insert.bind('map:'+key,JSON.stringify({live_keys:['old']})).run();
   for(let i=0;i<encoded.records.length;i+=64)await binding.batch(encoded.records.slice(i,i+64).map(record=>insert.bind(record.key,JSON.stringify(record.value))));
   const leafKeys=encoded.records.filter(record=>record.value.kind==='leaf').slice(0,64).map(record=>record.key);assert.equal(leafKeys.length,64);
   await assert.rejects(()=>binding.prepare('SELECT key,value FROM ranking_state WHERE key IN ('+leafKeys.map(()=>'?').join(',')+')').bind(...leafKeys).all(),error=>error.code==='QUERY_RESULT_BYTES');
   let maxKeys=0;const physicalMany=async keys=>{maxKeys=Math.max(maxKeys,keys.length);const result=new Map();for(let i=0;i<keys.length;i+=16){const part=keys.slice(i,i+16),rows=(await binding.prepare('SELECT key,value FROM ranking_state WHERE key IN ('+part.map(()=>'?').join(',')+')').bind(...part).all()).results;for(const row of rows)result.set(row.key,JSON.parse(row.value));}return result;};
   const decoded=await decodeBounded(key,encoded.value,physicalMany);assert.equal(hash(jbytes(decoded)),hash(jbytes(value)));assert.equal(hash(jbytes(decodeBoundedSync(key,encoded.value,loader(mapFor(encoded))))),hash(jbytes(value)));
   const before=binding.snapshotMetrics();await assert.rejects(()=>binding.batch([insert.bind(key,JSON.stringify(encoded.value)),insert.bind('map:'+key,JSON.stringify(liveMap))]),error=>error.code==='KV_VALUE_BYTES');
   assert.deepEqual(JSON.parse(db.prepare('SELECT value FROM ranking_state WHERE key=?').get(key).value),{old_success:true});assert.deepEqual(JSON.parse(db.prepare('SELECT value FROM ranking_state WHERE key=?').get('map:'+key).value),{live_keys:['old']});
   const after=binding.snapshotMetrics();assert.equal(after.sqlite_rolled_back_direct_changes-before.sqlite_rolled_back_direct_changes,1);
   return {logical_bytes:LIMITS.logicalBytes,physical_records:encoded.records.length,live_keys_count:encoded.keys.length,raw_live_keys_map_bytes:mapBytes,raw_map_rejected:true,old_success_preserved:true,codec_callback_max_keys:maxKeys,SQL_load_page_keys:16,strict_metrics:after};
  }finally{binding.dispose();db.close();}
 });
}finally{
 const report={kind:'Independent OFFLINE codec-component review; author19 tests excluded',scope:'Only copied frozen component and own strict binding; no v9 main source',runtime:process.version,source_network_requests:0,production_DB:false,cloud_resources:false,author_manifest:manifest,tests,passed:tests.filter(test=>test.status==='passed').length,failed:tests.filter(test=>test.status==='failed').length,findings:[],code_hash:hash(await fs.readFile(fileURLToPath(import.meta.url))),integration_conditions:['PhysicalMany must bound query result bytes below2MiB even when codec requests64refs','Raw generic-map live_keys must stay below128KiB; explicit refusal and old success retention are acceptable; never encode the map to hide SQL references','Local Node tests are not D1/Workers/Sites/cloud acceptance']};
 await fs.writeFile(path.join(root,'independent-codec-review.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({passed:report.passed,failed:report.failed,report:'independent-codec-review.json'}));
}

import {encodeBounded,decodeBounded,chunkPrefixFor} from './bounded-json.mjs';
import {ensureProjectionIntegrity,projectionIntegrityCondition,chunkOwnerKey,logicalPlatform,protectedLogicalKey} from './projection-integrity.mjs';

const utf8=new TextEncoder();
export const KV_LIMITS=Object.freeze({valueBytes:128*1024,parameterBytes:96*1024,resultBytes:1024*1024,keysPerRead:512,statementsPerBatch:12});
const bytes=value=>utf8.encode(value).byteLength;

function keyGroups(keys){
 const groups=[];let group=[],size=2;
 for(const key of new Set(keys)){
  if(typeof key!=='string'||bytes(key)>16384)throw new Error('存储引用键无效或过长');
  const length=bytes(JSON.stringify(key))+1;
  if(group.length&&(group.length>=KV_LIMITS.keysPerRead||size+length>KV_LIMITS.parameterBytes)){groups.push(group);group=[];size=2;}
  group.push(key);size+=length;
 }
 if(group.length)groups.push(group);return groups;
}

/** Fetch physical values with one bounded JSON parameter and a bounded result per call. */
export async function readPhysicalMany(binding,keys){
 const found=new Map();
 for(const group of keyGroups(keys)){
  let pending=group;
  while(pending.length){
   const result=await binding.prepare("WITH wanted AS (SELECT value AS key FROM json_each(?)), sized AS (SELECT s.key,s.value,length(CAST(json_quote(s.value) AS BLOB))+length(CAST(json_quote(s.key) AS BLOB))+64 AS bytes FROM ranking_state s JOIN wanted w ON w.key=s.key), limited AS (SELECT key,value,sum(bytes) OVER (ORDER BY key) AS result_bytes FROM sized) SELECT key,value FROM limited WHERE result_bytes<=? ORDER BY key").bind(JSON.stringify(pending),KV_LIMITS.resultBytes).all();
   const rows=result.results||[];
   if(!rows.length){
    // A legacy record can exceed the new per-value bound. Read it alone, without
    // silently treating an existing observation as absent; new writes are bounded.
    const first=await binding.prepare('SELECT key,value FROM ranking_state WHERE key IN (SELECT value FROM json_each(?)) ORDER BY key LIMIT 1').bind(JSON.stringify(pending)).first();
    if(!first)break;
    rows.push(first);
   }
   const received=new Set();
   for(const row of rows){if(!pending.includes(row.key))throw new Error('存储返回了请求范围外的记录');received.add(row.key);found.set(row.key,JSON.parse(row.value));}
   pending=pending.filter(key=>!received.has(key));
  }
 }
 return found;
}

export async function readLogicalMany(binding,keys){
 const physical=await readPhysicalMany(binding,keys),decoded=new Map();
 // Decode independent roots concurrently; every root loads its tree by layers.
 // No persistent read cache is written by a GET request.
 for(const [key,value] of physical)decoded.set(key,await decodeBounded(key,value,refs=>readPhysicalMany(binding,refs)));
 return decoded;
}

function guard(owner,at){
 if(!owner)return {sql:'',args:[]};
 const projection=owner.projection;
 return {sql:" AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.token')=? AND json_extract(value,'$.until')>?) AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND value=?)"+(owner.mode==='scheduled'?" AND EXISTS (SELECT 1 FROM ranking_state WHERE key='own:official:schedule' AND json_extract(value,'$.enabled')=1)":'')+(owner.pass_generation?" AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.generation')=?)":'')+(projection?" AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.current_observation_id')=? AND json_extract(value,'$.current_snapshot_id')=?) AND COALESCE((SELECT CAST(value AS INTEGER) FROM ranking_state WHERE key=?),0)=? AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.id')=?)":''),args:['own:lease:'+owner.platform,owner.token,at,'own:active:'+owner.platform,JSON.stringify(owner.id),...(owner.pass_generation?['own:catalog-pass:'+owner.platform,owner.pass_generation]:[]),...(projection?['own:meta:'+owner.platform,projection.observation_id,projection.snapshot_id,'own:projection-revision:'+owner.platform,projection.revision,'own:projection-build:'+owner.platform,projection.build_id]:[])]};
}

export function guardedStatement(binding,key,value,ignore=false,owner=null,at=Date.now(),publication=null){
 const encoded=JSON.stringify(value);
 if(bytes(encoded)>=KV_LIMITS.valueBytes)throw new Error('记录必须先分块再写入');
 const condition=guard(owner,at);
 if(publication?.revision){const integrity=projectionIntegrityCondition();condition.sql+=" AND COALESCE((SELECT CAST(value AS INTEGER) FROM ranking_state WHERE key=?),0)=? AND "+integrity.sql;condition.args.push('own:projection-revision:'+publication.revision.platform,publication.revision.revision,...integrity.args);}
 if(publication?.latch){condition.sql+=" AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.id')=?)";condition.args.push(publication.latch.key,publication.latch.id);}
 return binding.prepare('INSERT '+(ignore?'OR IGNORE ':'')+'INTO ranking_state(key,value) SELECT ?,? WHERE 1'+condition.sql+(ignore?'':' ON CONFLICT(key) DO UPDATE SET value=excluded.value')).bind(key,encoded,...condition.args);
}

function bulkStatement(binding,records,ignore,owner,at){
 const text=JSON.stringify(records.map(record=>({key:record.key,value:JSON.stringify(record.value)})));
 if(bytes(text)>KV_LIMITS.parameterBytes)throw new Error('分段写入参数超出字节上限');
 const condition=guard(owner,at);
 return binding.prepare('INSERT '+(ignore?'OR IGNORE ':'')+"INTO ranking_state(key,value) SELECT json_extract(i.value,'$.key'),json_extract(i.value,'$.value') FROM json_each(?) i WHERE 1"+condition.sql+(ignore?'':' ON CONFLICT(key) DO UPDATE SET value=excluded.value WHERE ranking_state.value!=excluded.value')).bind(text,...condition.args);
}

function recordGroups(records){
 const groups=[];let group=[],size=2,ignore;
 for(const record of records){
  const recordBytes=bytes(JSON.stringify({key:record.key,value:JSON.stringify(record.value)}))+1;
  if(recordBytes+2>KV_LIMITS.parameterBytes){
   if(group.length){groups.push({records:group,ignore});group=[];size=2;}
   // One physical record can be <128 KiB while its escaped parameter exceeds
   // 96 KiB. Its two direct bound values stay below the physical-value limit.
   groups.push({single:record});continue;
  }
  if(group.length&&(ignore!==!!record.ignore||size+recordBytes>KV_LIMITS.parameterBytes)){groups.push({records:group,ignore});group=[];size=2;}
  ignore=!!record.ignore;group.push(record);size+=recordBytes;
 }
 if(group.length)groups.push({records:group,ignore});return groups;
}

/**
 * Immutable blocks are staged first. Only the final atomic batch publishes
 * roots, indexes and current pointers, so a failed segment preserves the last
 * successful observation. Caller supplies one final mutable root as a barrier.
 */
export async function writeLogicalRecords(binding,records,{owner=null,at=Date.now(),finalKeys=[],clock=null,trackKeys=[],beforePublish=null}={}){
 await ensureProjectionIntegrity(binding);
 const finals=new Set(finalKeys),tracked=new Set(trackKeys),roots=new Map(),staging=new Map(),publish=[];
 for(const record of records){
  const encoded=await encodeBounded(record.key,record.value,{compress:true,...(record.inlineBytes!==undefined?{inlineBytes:record.inlineBytes}:{})});
  for(const chunk of encoded.records)staging.set(chunk.key,chunk);
  const root={...record,value:encoded.value};
  if(tracked.has(record.key))roots.set(record.key,{value:encoded.value,keys:encoded.keys});
  let mapping;
  const protectedKey=protectedLogicalKey(record.key),cache=/^own:(?:view|projection):/.test(record.key);
  if(encoded.keys.length||!record.ignore&&(protectedKey||cache)){
   const namespace=encoded.value?.namespace||await chunkPrefixFor(record.key),key=chunkOwnerKey(namespace);
   mapping={key,value:{version:9,logical_key:record.key,platform:logicalPlatform(record.key),protected:protectedKey,cache,live_keys:encoded.keys},ignore:!!record.ignore};
  }
  if(finals.has(record.key)){if(mapping)publish.push(mapping);publish.push(root);}else{if(mapping)staging.set(mapping.key,mapping);staging.set(root.key,root);}
 }
 if(publish.filter(record=>finals.has(record.key)).length!==finals.size)throw new Error('原子发布记录不完整');
 const now=()=>clock?clock():at;
 const groups=recordGroups([...staging.values()]);
 for(let offset=0;offset<groups.length;offset+=KV_LIMITS.statementsPerBatch){
  const writeAt=now(),queries=groups.slice(offset,offset+KV_LIMITS.statementsPerBatch).map(group=>group.single?guardedStatement(binding,group.single.key,group.single.value,!!group.single.ignore,owner,writeAt):bulkStatement(binding,group.records,group.ignore,owner,writeAt));
  await binding.batch(queries);
 }
 const checked=beforePublish?await beforePublish():null;
 if(beforePublish&&!checked)throw new Error('正式发布依赖守卫缺失');
 if(checked&&(!/^[a-z]{1,64}$/.test(checked.platform)||!Number.isSafeInteger(checked.revision)||checked.revision<0||owner&&checked.platform!==owner.platform))throw new Error('正式发布依赖守卫无效');
 const finalAt=now();
 if(publish.length){
  const latch=checked?{key:'own:publication-guard:'+checked.platform,id:crypto.randomUUID()}:null;
  const queries=publish.map(record=>guardedStatement(binding,record.key,record.value,!!record.ignore,owner,finalAt,latch?{latch}:null));
  if(latch)queries.unshift(guardedStatement(binding,latch.key,{id:latch.id,platform:checked.platform,created_at:new Date(finalAt).toISOString()},false,owner,finalAt,{revision:checked}));
  const batch=await binding.batch(queries),results=latch?batch.slice(1):batch;
  if(latch&&!(batch[0]?.meta?.changes>0)){const error=new Error('计数质量引用在正式提交前已变化，保留上次成功观测');error.code='GOODSHORT_QUALITY_REFERENCE_STALE';error.quality_reference_invalid=true;throw error;}
  // The barrier must be an ordinary upsert, whose matched owner writes one row.
  const barrier=publish.findLastIndex(record=>finals.has(record.key)&&!record.ignore);
  // D1 includes trigger side effects in changes. A guarded, non-ignore upsert
  // changes at least its target row; a rejected SELECT WHERE guard changes zero.
  if(owner&&(barrier<0||!(results[barrier]?.meta?.changes>0))){const error=new Error('发布写入权或采集代际已失效，保留上次成功观测');if(owner.projection)error.code='PROJECTION_STALE';throw error;}
  return {results,physical_roots:publish.length,staged_records:staging.size,roots};
 }
 return {results:[],physical_roots:0,staged_records:staging.size,roots};
}

/** Only mutable progress/cache namespaces may discard unreachable blocks. */
export async function pruneMutableChunks(binding,key,current,{owner=null,at=Date.now()}={}){
 if(!/^own:(?:catalog:[a-z]+|catalog-pass:[a-z]+(?::checkpoint:[a-f0-9-]{36})?|catalog-pass-batch:[a-z]+:[^:]+:\d{5}|view:[a-z]+:(?:cumulative|1h|24h|168h)|projection:[a-z]+)$/.test(key))throw new Error('禁止清理正式历史分块');
 if(!current||!Array.isArray(current.keys))throw new Error('缺少当前分块集合');
 const prefix=await chunkPrefixFor(key),keep=new Set(current.keys),condition=guard(owner,at),root=JSON.stringify(current.value);let after='';
 while(true){
  const rows=(await binding.prepare('SELECT key FROM ranking_state WHERE key>=? AND key<? AND key>? ORDER BY key LIMIT 512').bind(prefix,prefix+'\uffff',after).all()).results||[];
  if(!rows.length)return;
  const obsolete=rows.map(row=>row.key).filter(candidate=>!keep.has(candidate));
  for(const group of keyGroups(obsolete))await binding.prepare('DELETE FROM ranking_state WHERE key IN (SELECT value FROM json_each(?)) AND EXISTS (SELECT 1 FROM ranking_state WHERE key=? AND value=?)'+condition.sql).bind(JSON.stringify(group),key,root,...condition.args).run();
  after=rows.at(-1).key;
 }
}

import {buildGoodshortComparisonRefs,validateGoodshortComparisonRefs,CHANNEL,SEMANTIC} from './goodshort-api-schema.mjs';
import {ensureProjectionIntegrity,projectionIntegrityAvailable} from './projection-integrity.mjs';

const platform='goodshort';
const error=message=>Object.assign(new Error('GoodShort 计数质量引用：'+message),{code:'GOODSHORT_QUALITY_REFERENCE_STALE',quality_reference_invalid:true});
const revision=async store=>{const value=(await store.get('own:projection-revision:'+platform))??0;if(!Number.isSafeInteger(value)||value<0)throw error('正式数据变更版本无效');return value;};
const comparable=row=>row?.platform===platform&&row.language==='en'&&row.id===platform+':en:'+row.work_id&&row.counter?.field==='viewCount'&&row.counter.semantic_version===SEMANTIC&&row.counter.precision==='public_integer';
const previous=({observation,snapshot})=>({observation_id:observation.id,snapshot_id:snapshot.id,read_at:observation.observed_at,row_times:observation.row_times,rows:snapshot.rows.map(row=>({...row,source_read_at:observation.row_times?.[row.id]||observation.observed_at}))});

async function pair(store,observationId,snapshotId=null,cache=new Map()){
 const key=observationId+':'+(snapshotId||'');
 if(cache.has(key))return cache.get(key);
 if(snapshotId&&await store.get('own:invalid:'+snapshotId))return null;
 const observation=await store.get('own:observation:'+platform+':'+observationId);
 if(!observation||observation.id!==observationId||observation.platform!==platform||snapshotId&&observation.snapshot_id!==snapshotId)throw error('正式观测身份或内容缺失');
 if(await store.get('own:invalid:'+observation.snapshot_id))return null;
 const snapshot=await store.get('own:snapshot:'+observation.snapshot_id);
 if(!snapshot||snapshot.id!==observation.snapshot_id||snapshot.platform!==platform||!Array.isArray(snapshot.rows))throw error('正式观测的快照闭包缺失');
 const result={observation,snapshot,rows:new Map(snapshot.rows.map(row=>[row.id,row]))};
 cache.set(key,result);cache.set(observation.id+':'+snapshot.id,result);return result;
}

async function referenceRow(store,id,ref,cache){
 const source=await pair(store,ref.anchor.observation_id,ref.anchor.snapshot_id,cache);
 if(!source)return null;
 const row=source.rows.get(id),clock=source.observation.row_times?.[id];
 if(source.observation.coverage?.channel!==CHANNEL||!comparable(row)||row.work_id!==ref.work_id||row.language!==ref.language||row.counter.comparison_eligible===false||row.counter.value!==ref.value||clock!==ref.anchor.read_at)throw error('阈值与原观测的作品、通道、数值或读取时钟不一致');
 return row;
}

async function* historyPairs(store,cache,{upper=Number.MAX_SAFE_INTEGER,after='\uffff'}={}){
 for(;;){
  const records=(await store.db.prepare("SELECT key,json_extract(value,'$.at_ms') AS at_ms,json_extract(value,'$.snapshot_id') AS snapshot_id FROM ranking_state WHERE key LIKE ? AND (json_extract(value,'$.at_ms')<? OR (json_extract(value,'$.at_ms')=? AND key<?)) ORDER BY json_extract(value,'$.at_ms') DESC,key DESC LIMIT 32").bind('own:observation:goodshort:%',upper,upper,after).all()).results||[];
  if(!records.length)return;
  for(const record of records){const candidate=await pair(store,record.key.slice('own:observation:goodshort:'.length),record.snapshot_id,cache);if(candidate?.observation.coverage?.channel===CHANNEL)yield candidate;}
  upper=records.at(-1).at_ms;after=records.at(-1).key;
  if(!Number.isFinite(upper))throw error('历史观测的排序时钟无效');
 }
}

/** A quality threshold is not a time-window baseline. No saved count is changed. */
export async function readGoodshortComparisonRefs(store,{ids=null,anchor=undefined}={}){
 if(ids!==null&&(!Array.isArray(ids)||ids.length>20000||new Set(ids).size!==ids.length||ids.some(id=>!/^goodshort:en:\d{5,24}$/.test(id))))throw error('待回查作品集合无效');
 if(anchor===undefined)await ensureProjectionIntegrity(store.db);else if(!await projectionIntegrityAvailable(store.db))throw error('冻结回查的变更保护缺失');
 const before=await revision(store),cache=new Map();
 let selected;
 if(anchor!==undefined){
  if(anchor===null)return buildGoodshortComparisonRefs(null);
  selected=await pair(store,anchor.observation_id,anchor.snapshot_id,cache);
  if(!selected||selected.observation.observed_at!==anchor.read_at||selected.observation.coverage?.channel!==CHANNEL)throw error('本轮冻结回查上下文已撤回或不一致');
 }else{
  const meta=await store.get('own:meta:'+platform);
  if(!meta?.current_observation_id&&!meta?.current_snapshot_id)return buildGoodshortComparisonRefs(null);
  if(!meta?.current_observation_id||!meta?.current_snapshot_id)throw error('当前成功指针不完整');
  selected=await pair(store,meta.current_observation_id,meta.current_snapshot_id,cache);
 }
 if(selected?.observation.coverage?.channel!==CHANNEL)selected=null;
 if(!selected){
  // The two-part archive cursor includes equal timestamps and has no count cap.
  for await(const candidate of historyPairs(store,cache)){selected=candidate;break;}
 }
 if(!selected){if(await revision(store)!==before)throw error('选择阈值时正式数据改变');return buildGoodshortComparisonRefs(null);}
 const refs=buildGoodshortComparisonRefs(previous(selected)),targets=new Set(ids??Object.keys(refs.by_id)),unresolved=new Set(targets);
 for(const [id,ref]of Object.entries(refs.by_id)){if(!targets.has(id)||!await referenceRow(store,id,ref,cache))delete refs.by_id[id];else unresolved.delete(id);}
 if(unresolved.size)for await(const candidate of historyPairs(store,cache,{upper:selected.observation.at_ms,after:'own:observation:goodshort:'+selected.observation.id})){
  const older=buildGoodshortComparisonRefs(previous(candidate));
  for(const id of unresolved){const ref=older.by_id[id];if(ref&&await referenceRow(store,id,ref,cache)){refs.by_id[id]=ref;unresolved.delete(id);}}
  if(!unresolved.size)break;
 }
 if(await revision(store)!==before)throw error('选择阈值时正式数据改变');
 validateGoodshortComparisonRefs(refs);return refs;
}

/** Recheck frozen dependencies at resume and immediately before publication. */
export async function validateGoodshortComparisonReferences(store,refs){
 validateGoodshortComparisonRefs(refs);
 if(!await projectionIntegrityAvailable(store.db))throw error('正式数据变更保护缺失，拒绝发布');
 const before=await revision(store),cache=new Map();
 if(refs.anchor){
  const source=await pair(store,refs.anchor.observation_id,refs.anchor.snapshot_id,cache);
  if(!source)throw error('本轮引用的正式观测已撤回，需重新采集');
  if(source.observation.coverage?.channel!==CHANNEL||source.observation.observed_at!==refs.anchor.read_at)throw error('共享阈值观测或时钟不一致');
 }
 for(const [id,ref]of Object.entries(refs.by_id))if(!await referenceRow(store,id,ref,cache))throw error('本轮继承的计数阈值已撤回，需重新采集');
 if(await revision(store)!==before||!await projectionIntegrityAvailable(store.db))throw error('核对阈值时正式数据或变更保护改变');
 return {platform,revision:before};
}

// API page staging does not mutate formal data. Reuse an in-memory validation
// only for this exact frozen object while the protected platform epoch agrees.
// Formal publication always uses the uncached validator above.
export function goodshortReferenceValidator(store){
 let frozen=null,checked=null;
 return async refs=>{
  if(refs===frozen&&checked&&await revision(store)===checked.revision&&await projectionIntegrityAvailable(store.db))return checked;
  const valid=await validateGoodshortComparisonReferences(store,refs);frozen=refs;checked=valid;return valid;
 };
}

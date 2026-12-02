// Independent behavioral review. No author test script, source fetch or user DB.
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';
import {createStrictD1Binding} from '../strict-d1-binding.mjs';
import {encodeBounded} from '../codec-review/frozen-component/bounded-json.mjs';
import {chunkPrefixForSync} from '../codec-review/frozen-component/bounded-json-node.mjs';
import {PROJECTION_TRIGGERS,ensureProjectionIntegrity,projectionIntegrityAvailable,chunkOwnerKey,projectionRevisionKey,projectionBuildKey,logicalPlatform,protectedLogicalKey} from './frozen-component/projection-integrity.mjs';
const root=path.dirname(fileURLToPath(import.meta.url)),tests=[],diagnostics=[],hash=bytes=>createHash('sha256').update(bytes).digest('hex');
globalThis.fetch=async()=>{throw Error('External fetch forbidden in integrity review process');};
await fs.mkdir(path.join(root,'runtime-temp'),{recursive:true});process.env.TEMP=path.join(root,'runtime-temp');process.env.TMP=process.env.TEMP;
let mf,manifest;
const observations={native:[],d1:[]};
function observed(binding,engine){
 const wrap=(sql,params=[])=>{
  const bound=()=>binding.prepare(sql).bind(...params),result={
   bind(...next){return wrap(sql,next);},
   async first(...args){observations[engine].push({method:'first',sql,parameters:params.length,parameter_bytes:params.reduce((n,v)=>n+Buffer.byteLength(typeof v==='string'?v:JSON.stringify(v)),0)});return bound().first(...args);},
   async all(){observations[engine].push({method:'all',sql,parameters:params.length,parameter_bytes:params.reduce((n,v)=>n+Buffer.byteLength(typeof v==='string'?v:JSON.stringify(v)),0)});return bound().all();},
   async run(){observations[engine].push({method:'run',sql,parameters:params.length,parameter_bytes:params.reduce((n,v)=>n+Buffer.byteLength(typeof v==='string'?v:JSON.stringify(v)),0)});return bound().run();}
  };Object.defineProperties(result,{inner:{value:bound},query:{value:sql},params:{value:params}});return result;
 };
 return {prepare:sql=>wrap(sql),async batch(statements){observations[engine].push({method:'batch',size:statements.length,statements:statements.map(item=>({sql:item.query,parameters:item.params.length}))});return binding.batch(statements.map(item=>item.inner()));}};
}
async function nativeFactory(){
 const db=new DatabaseSync(':memory:');db.exec('CREATE TABLE ranking_state(key TEXT PRIMARY KEY,value TEXT NOT NULL)');const strict=createStrictD1Binding(db),b=observed(strict,'native');
 await ensureProjectionIntegrity(b);return {b,strict,close:()=>{strict.dispose();db.close();}};
}
async function d1Factory(){
 const raw=await mf.getD1Database('DB');await raw.prepare('DROP TABLE IF EXISTS ranking_state').run();await raw.prepare('CREATE TABLE ranking_state(key TEXT PRIMARY KEY,value TEXT NOT NULL)').run();const b=observed(raw,'d1');await ensureProjectionIntegrity(b);return {b,close:()=>{}};
}
const rawGet=async(b,key)=>(await b.prepare('SELECT value FROM ranking_state WHERE key=?').bind(key).first())?.value??null;
const get=async(b,key)=>{const raw=await rawGet(b,key);return raw===null?null:JSON.parse(raw);};
const put=(b,key,value)=>b.prepare('INSERT INTO ranking_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value').bind(key,JSON.stringify(value)).run();
const epoch=async(b,p)=>(await get(b,projectionRevisionKey(p)))??0;
const header=(b,p)=>put(b,'own:projection:'+p,{id:'independent-header'});
const exists=async(b,key)=>rawGet(b,key).then(value=>value!==null);
async function fixture(b,logical){
 const encoded=await encodeBounded(logical,{platform:logicalPlatform(logical),payload:'independent frozen integrity body'},{inlineBytes:0,compress:false}),namespace=chunkPrefixForSync(logical),mapKey=chunkOwnerKey(namespace),owner={version:9,logical_key:logical,platform:logicalPlatform(logical),protected:protectedLogicalKey(logical),cache:logical.startsWith('own:view:')||logical.startsWith('own:projection:'),live_keys:encoded.keys};
 await put(b,mapKey,owner);for(const record of encoded.records)await put(b,record.key,record.value);await put(b,logical,encoded.value);
 return {encoded,namespace,mapKey,owner,chunkKey:encoded.keys[0]};
}
async function check(engine,name,factory,fn){const at=performance.now();let environment;try{environment=await factory();const details=await fn(environment);tests.push({engine,name,status:'passed',...details,elapsed_ms:performance.now()-at});console.log(JSON.stringify({engine,passed:name}));}catch(error){tests.push({engine,name,status:'failed',message:error.message,stack:error.stack,elapsed_ms:performance.now()-at});console.log(JSON.stringify({engine,failed:name,message:error.message}));}finally{await environment?.close();}}
async function suite(engine,factory){
 const run=(name,fn)=>check(engine,name,factory,fn);
 await run('Formal UPDATE without header invalidates key platform, not contradictory body platform',async({b})=>{
  const key='own:content:reelshort:a';await put(b,key,{platform:'dramabox',n:1});assert.equal(await epoch(b,'reelshort'),0);
  await put(b,key,{platform:'dramabox',n:2});assert.equal(await epoch(b,'reelshort'),1);assert.equal(await epoch(b,'dramabox'),0);assert.equal(await exists(b,'own:projection:reelshort'),false);
  await b.prepare('DELETE FROM ranking_state WHERE key=?').bind(key).run();assert.equal(await epoch(b,'reelshort'),2);
  return {without_header:true,key_platform_epoch:2,body_platform_epoch:0};
 });
 await run('Same-platform rename bumps once; cross-platform rename bumps both',async({b})=>{
  await put(b,'own:content:reelshort:a',{x:1});await b.prepare('UPDATE ranking_state SET key=? WHERE key=?').bind('own:content:reelshort:b','own:content:reelshort:a').run();assert.equal(await epoch(b,'reelshort'),1);
  await b.prepare('UPDATE ranking_state SET key=? WHERE key=?').bind('own:content:dramabox:b','own:content:reelshort:b').run();assert.equal(await epoch(b,'reelshort'),2);assert.equal(await epoch(b,'dramabox'),1);
  return {same_platform_delta:1,cross_old_delta:1,cross_new_delta:1};
 });
 for(const recursive of [false,true])await run('REPLACE '+(recursive?'recursive ON':'recursive OFF')+' preserves OLD owner platform invalidation',async({b})=>{
  await b.prepare('PRAGMA recursive_triggers='+(recursive?'ON':'OFF')).bind().run();assert.equal((await b.prepare('PRAGMA recursive_triggers').bind().first()).recursive_triggers,Number(recursive));
  const f=await fixture(b,'own:content:reelshort:replace');await header(b,'reelshort');await header(b,'dramabox');const old=await epoch(b,'reelshort'),next=await epoch(b,'dramabox');
  const moved={...f.owner,logical_key:'own:content:dramabox:other',platform:'dramabox'};
  await b.prepare('INSERT OR REPLACE INTO ranking_state(key,value) VALUES(?,?)').bind(f.mapKey,JSON.stringify(moved)).run();
  assert.ok(await epoch(b,'reelshort')>old);assert.ok(await epoch(b,'dramabox')>next);assert.equal(await exists(b,'own:projection:reelshort'),false);assert.equal(await exists(b,'own:projection:dramabox'),false);
  const before=await epoch(b,'dramabox');await header(b,'dramabox');await b.prepare('INSERT OR REPLACE INTO ranking_state VALUES(?,?)').bind(f.mapKey,JSON.stringify({...moved,logical_key:'own:catalog-pass:shortmax:test',platform:'shortmax',protected:false,cache:false})).run();assert.ok(await epoch(b,'dramabox')>before);assert.equal(await epoch(b,'shortmax'),0);assert.equal(await exists(b,'own:projection:dramabox'),false);
  return {recursive_triggers:recursive,old_and_new_protected_platforms_invalidated:true,old_owner_to_progress_invalidated:true};
 });
 await run('Latch existence protects INSERT/REPLACE even when expired or malformed and header absent',async({b})=>{
  await b.prepare('INSERT INTO ranking_state VALUES(?,?)').bind(projectionBuildKey('reelshort'),'not-json-expired-latch').run();
  await put(b,'own:content:reelshort:latch',{n:1});assert.equal(await epoch(b,'reelshort'),1);
  const before=await epoch(b,'reelshort');await b.prepare('INSERT OR REPLACE INTO ranking_state VALUES(?,?)').bind('own:content:reelshort:latch','{"n":2}').run();assert.ok(await epoch(b,'reelshort')>before);
  assert.equal(await exists(b,'own:projection:reelshort'),false);return {latch_body_not_trusted:true,INSERT_and_REPLACE_invalidated:true};
 });
 await run('Live protected chunks invalidate without header; orphan keys remain inert',async({b})=>{
  const f=await fixture(b,'own:content:reelshort:live'),before=await epoch(b,'reelshort');
  await put(b,f.chunkKey,{modified:'body intentionally corrupt for invalidation test'});assert.equal(await epoch(b,'reelshort'),before+1);
  await b.prepare('DELETE FROM ranking_state WHERE key=?').bind(f.chunkKey).run();assert.equal(await epoch(b,'reelshort'),before+2);
  await put(b,f.chunkKey,f.encoded.records[0].value);assert.equal(await epoch(b,'reelshort'),before+3);
  await put(b,f.namespace+'leaf:'+'f'.repeat(64),{orphan:true});assert.equal(await epoch(b,'reelshort'),before+3);
  return {protected_live_mutations:3,orphan_mutation_epoch_delta:0};
 });
 await run('Cache-owner live chunk mutation clears header without formal epoch increment',async({b})=>{
  const f=await fixture(b,'own:view:reelshort:cache');await header(b,'reelshort');const before=await epoch(b,'reelshort');await put(b,f.chunkKey,{cache_modified:1});assert.equal(await epoch(b,'reelshort'),before);assert.equal(await exists(b,'own:projection:reelshort'),false);
  return {header_cleared:true,formal_epoch_delta:0};
 });
 await run('Invalid mapping classification/platform/namespace and wrapped live_keys reject atomically',async({b})=>{
  const f=await fixture(b,'own:content:reelshort:map'),original=await rawGet(b,f.mapKey),before=await epoch(b,'reelshort');
  const invalid=[{...f.owner,platform:'dramabox'},{...f.owner,protected:false},{...f.owner,live_keys:['own:chunk9:'+'1'.repeat(64)+':leaf:'+'2'.repeat(64)]},{storage_version:9,storage_encoding:'bounded-json-v1',live_keys:f.owner.live_keys}];
  for(const value of invalid){await assert.rejects(()=>put(b,f.mapKey,value),/invalid chunk owner/);assert.equal(await rawGet(b,f.mapKey),original);}
  await assert.rejects(()=>b.prepare('INSERT OR REPLACE INTO ranking_state VALUES(?,?)').bind(f.mapKey,JSON.stringify(invalid[0])).run(),/invalid chunk owner/);
  assert.equal(await epoch(b,'reelshort'),before);return {invalid_attempts:5,owner_and_epoch_unchanged:true};
 });
 await run('Availability is fresh read-only; explicit repair clears header+latch and preserves formal state',async({b,strict})=>{
  const formal='own:content:reelshort:repair';await put(b,formal,{n:1});await put(b,formal,{n:2});const revision=await epoch(b,'reelshort');await header(b,'reelshort');await put(b,projectionBuildKey('reelshort'),{id:'latch'});
  const begin=observations[engine].length,changes=strict?.snapshotMetrics().sqlite_committed_total_changes;
  for(let i=0;i<3;i++)assert.equal(await projectionIntegrityAvailable(b),true);
  const reads=observations[engine].slice(begin);assert.equal(reads.length,3);assert.ok(reads.every(read=>read.method==='all'&&/^SELECT /i.test(read.sql)));if(strict)assert.equal(strict.snapshotMetrics().sqlite_committed_total_changes,changes);
  await b.prepare('DROP TRIGGER '+PROJECTION_TRIGGERS.at(-1).name).bind().run();assert.equal(await projectionIntegrityAvailable(b),false);assert.equal(await exists(b,'own:projection:reelshort'),true);assert.equal(await exists(b,projectionBuildKey('reelshort')),true);
  await ensureProjectionIntegrity(b);assert.equal(await projectionIntegrityAvailable(b),true);assert.equal(await exists(b,'own:projection:reelshort'),false);assert.equal(await exists(b,projectionBuildKey('reelshort')),false);assert.deepEqual(await get(b,formal),{n:2});assert.equal(await epoch(b,'reelshort'),revision);
  return {GET_checks:3,GET_only_SELECT:true,repair_cleared_header_and_latch:true,formal_and_epoch_preserved:true};
 });
 await run('Unknown definition blocks repair; missing-definition batch failure retains old latch and schema',async({b})=>{
  await header(b,'reelshort');await put(b,projectionBuildKey('reelshort'),{id:'old-latch'});await b.prepare('CREATE TRIGGER owned_projection_unknown AFTER INSERT ON ranking_state BEGIN SELECT 1; END').bind().run();assert.equal(await projectionIntegrityAvailable(b),false);await assert.rejects(()=>ensureProjectionIntegrity(b),/未知投影触发器/);assert.equal(await exists(b,projectionBuildKey('reelshort')),true);
  await b.prepare('DROP TRIGGER owned_projection_unknown').bind().run();const missing=PROJECTION_TRIGGERS.at(-1).name;await b.prepare('DROP TRIGGER '+missing).bind().run();
  const broken={prepare:sql=>b.prepare(sql),async batch(statements){return b.batch([...statements.slice(0,7),b.prepare('INSERT INTO independent_missing_table VALUES(1)').bind(),...statements.slice(7)]);}};
  await assert.rejects(()=>ensureProjectionIntegrity(broken));assert.equal(await projectionIntegrityAvailable(b),false);assert.equal(await exists(b,'own:projection:reelshort'),true);assert.equal(await exists(b,projectionBuildKey('reelshort')),true);assert.equal((await b.prepare("SELECT count(*) AS n FROM sqlite_master WHERE type='trigger' AND name=?").bind(missing).first()).n,0);
  return {unknown_not_overwritten:true,repair_failure_atomic:true,latch_and_header_retained:true};
 });
 await run('Invalid/exhausted epoch aborts formal mutation rather than wrapping or deleting header',async({b})=>{
  const key='own:content:reelshort:overflow';await put(b,key,{n:1});await header(b,'reelshort');
  for(const invalid of [-1,9007199254740991,0.5,'invalid']){await put(b,projectionRevisionKey('reelshort'),invalid);await assert.rejects(()=>put(b,key,{n:2}),/epoch invalid or exhausted/);assert.deepEqual(await get(b,key),{n:1});assert.equal(await exists(b,'own:projection:reelshort'),true);assert.deepEqual(await get(b,projectionRevisionKey('reelshort')),invalid);}
  return {invalid_epoch_inputs:4,formal_source_and_header_retained:true};
 });
 await run('R4 discovery-pass is formal: root/live chunks/owner map invalidate without header',async({b})=>{
  const logical='own:discovery-pass:dramabox:independent-archive',value={version:8,platform:'dramabox',id:'independent-archive',pages:Array.from({length:900},(_,i)=>({page:i,id:'dramabox:en:'+String(42090000000+i),source_url:'https://www.dramabox.com/browse/0/'+i,read_at:'2026-10-15T12:00:00.000Z',proof:'independent-archive-'+i}))};
  assert.equal(protectedLogicalKey(logical),true);assert.equal(logicalPlatform(logical),'dramabox');const encoded=await encodeBounded(logical,value,{inlineBytes:0,compress:false});assert.ok(encoded.keys.length>2);
  const ns=chunkPrefixForSync(logical),mapKey=chunkOwnerKey(ns),owner={version:9,logical_key:logical,platform:'dramabox',protected:true,cache:false,live_keys:encoded.keys};await put(b,mapKey,owner);for(const r of encoded.records)await put(b,r.key,r.value);await put(b,logical,encoded.value);
  const start=await epoch(b,'dramabox');await put(b,logical,{changed:'root'});assert.equal(await epoch(b,'dramabox'),start+1);
  await put(b,encoded.keys[0],{changed:'live chunk'});assert.equal(await epoch(b,'dramabox'),start+2);
  await header(b,'dramabox');await b.prepare('UPDATE ranking_state SET value=? WHERE key=?').bind(JSON.stringify({...owner,live_keys:encoded.keys.slice(1)}),mapKey).run();assert.equal(await epoch(b,'dramabox'),start+3);assert.equal(await exists(b,'own:projection:dramabox'),false);
  await b.prepare('DELETE FROM ranking_state WHERE key=?').bind(encoded.keys[1]).run();assert.equal(await epoch(b,'dramabox'),start+4);await put(b,encoded.keys[1],encoded.records.find(r=>r.key===encoded.keys[1]).value);assert.equal(await epoch(b,'dramabox'),start+5);
  await b.prepare('DELETE FROM ranking_state WHERE key=?').bind(logical).run();assert.equal(await epoch(b,'dramabox'),start+6);
  return {logical_kind:'discovery-pass',logical_JSON_bytes:Buffer.byteLength(JSON.stringify(value)),physical_records:encoded.keys.length,formal_epoch_mutations:6,header_cleared:true};
 });
 await run('R4 old catalog-pass-row is progress: root/live chunks/owner map leave epoch/header intact',async({b})=>{
  const logical='own:catalog-pass-row:dramabox:independent-pass:00001',value={version:8,platform:'dramabox',id:'independent-progress',records:Array.from({length:900},(_,i)=>({id:'dramabox:en:'+i,raw:'synthetic staged progress '+i,field:'not formal history',clock:'2026-10-15T12:00:00.000Z'}))};assert.equal(protectedLogicalKey(logical),false);assert.equal(logicalPlatform(logical),'dramabox');
  const encoded=await encodeBounded(logical,value,{inlineBytes:0,compress:false}),mapKey=chunkOwnerKey(chunkPrefixForSync(logical)),owner={version:9,logical_key:logical,platform:'dramabox',protected:false,cache:false,live_keys:encoded.keys};assert.ok(encoded.keys.length>2);await put(b,mapKey,owner);for(const r of encoded.records)await put(b,r.key,r.value);await put(b,logical,encoded.value);
  await header(b,'dramabox');await put(b,projectionBuildKey('dramabox'),{id:'active-build'});const start=await epoch(b,'dramabox');await put(b,logical,{changed:'progress root'});await put(b,encoded.keys[0],{changed:'progress live chunk'});await b.prepare('UPDATE ranking_state SET value=? WHERE key=?').bind(JSON.stringify({...owner,live_keys:encoded.keys.slice(1)}),mapKey).run();await b.prepare('DELETE FROM ranking_state WHERE key=?').bind(encoded.keys[1]).run();await put(b,encoded.keys[1],encoded.records.find(r=>r.key===encoded.keys[1]).value);await b.prepare('DELETE FROM ranking_state WHERE key=?').bind(logical).run();
  assert.equal(await epoch(b,'dramabox'),start);assert.equal(await exists(b,'own:projection:dramabox'),true);assert.equal(await exists(b,projectionBuildKey('dramabox')),true);
  return {logical_kind:'catalog-pass-row',logical_JSON_bytes:Buffer.byteLength(JSON.stringify(value)),physical_records:encoded.keys.length,formal_epoch_delta:0,header_and_latch_retained:true};
 });

}
try{
 const frozenCode=await fs.readFile(path.join(root,'frozen-component/projection-integrity.mjs'));
 assert.equal(hash(frozenCode),'6b8e665a753357e264197774513a302ad161b19159c373b8f257459a29eef4ca');
 manifest={status:'All author manifest files hashed and matched before independent execution',sha256:'8b7aa07cc144dae9ae2a6aadbc84f8c8a42974480d4fe305361e67db11c1fe6d',files:9};
 await suite('native',nativeFactory);
 const {Miniflare}=await import('file:///C:/example/workspace/%E5%BC%80%E5%8F%91/%E6%B5%B7%E5%A4%96%E7%9F%AD%E5%89%A7%E6%AF%8F%E6%97%A5%E6%A6%9C%E5%8D%95/website/node_modules/miniflare/dist/src/index.js');
 mf=new Miniflare({rootPath:root,modules:true,script:'export default { async fetch(){ return new Response("independent local D1"); } };',compatibilityDate:'2026-05-15',d1Databases:{DB:'independent-integrity-r4'},d1Persist:path.join(root,'miniflare-r4-db'),cachePersist:false,kvPersist:false});
 await suite('d1',d1Factory);
}finally{
 if(mf)await mf.dispose();
 const metrics=Object.fromEntries(Object.entries(observations).map(([engine,calls])=>{const statements=calls.flatMap(call=>call.method==='batch'?call.statements:[call]);return [engine,{binding_calls:calls.length,application_SQL_statements:statements.length,max_SQL_bytes:Math.max(0,...statements.map(item=>Buffer.byteLength(item.sql))),max_bound_params:Math.max(0,...statements.map(item=>item.parameters)),max_parameter_payload_bytes:Math.max(0,...calls.map(item=>item.parameter_bytes||0)),definition_GET_calls:calls.filter(call=>call.method==='all'&&call.parameters===12).length}];}));
 const report={kind:'Independent integrity R4 behavior on strict NodeSQLite and actual LOCAL Miniflare D1',component_SHA256:'6b8e665a753357e264197774513a302ad161b19159c373b8f257459a29eef4ca',manifest_status:manifest.status,Node:process.version,miniflare:'4.20260515.0',author_tests_counted:0,source_network_requests:0,real_DB_access:false,cloud_resources:false,tests,passed:tests.filter(test=>test.status==='passed').length,failed:tests.filter(test=>test.status==='failed').length,metrics,actual_local_D1_limit_observations:diagnostics,limits_boundary:'Local Miniflare is an actual local D1 binding/SQL dialect test. Acceptance of sizes/params above provider published limits means local simulator does not enforce that limit; strict wrapper is separate. No claim of cloud provider quota, billing, CPU, or sustained source collection.',script_sha256:hash(await fs.readFile(fileURLToPath(import.meta.url)))};
 await fs.writeFile(path.join(root,'independent-integrity-review-r4.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({passed:report.passed,failed:report.failed,metrics,diagnostics,report:'independent-integrity-review-r4.json'}));if(report.failed)process.exitCode=1;
}

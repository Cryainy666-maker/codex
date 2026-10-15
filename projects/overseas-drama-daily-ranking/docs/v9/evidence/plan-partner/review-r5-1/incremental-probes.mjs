import assert from 'node:assert/strict';
import {DatabaseSync,backup as sqliteBackup} from 'node:sqlite';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {OwnedStore} from './source/app/lib/owned-store.mjs';
import {createOwnedJob,executeOwnedJob,handleOwnedRequest} from './source/app/lib/owned-engine.mjs';
import {writeLogicalRecords} from './source/app/lib/bounded-kv.mjs';
import {chunkPrefixFor} from './source/app/lib/bounded-json.mjs';
import {createStrictD1Binding} from './source/scripts/testing/strict-d1-binding.mjs';
import {createSyntheticSource} from './source/scripts/testing/synthetic-source.mjs';
import {createSyntheticCohort} from './source/scripts/testing/synthetic-cohort.mjs';
import {validateDatabase} from './source/scripts/data-backup.mjs';
const dir=path.dirname(fileURLToPath(import.meta.url)),results=[],only=process.argv[2]||'';
const sha=v=>createHash('sha256').update(JSON.stringify(v)).digest('hex');
function memory(){const db=new DatabaseSync(':memory:');db.exec('CREATE TABLE ranking_state(key TEXT PRIMARY KEY NOT NULL,value TEXT NOT NULL)');const binding=createStrictD1Binding(db);return {db,binding,store:new OwnedStore(binding)};}
async function check(name,fn){if(only&&!name.includes(only))return;try{const evidence=await fn();results.push({name,passed:true,evidence});}catch(e){results.push({name,passed:false,error:e.stack});}}
async function fixture(hook=null){const f=memory(),source=createSyntheticSource({count:24}),job=(await createOwnedJob(f.store,'dramabox',{clock:source.clock})).job;if(hook)f.binding.setFaultHooks(hook(f));const done=await executeOwnedJob(f.store,job,{fetcher:source.fetcher,clock:source.clock,sleeper:source.sleeper,budgetMs:120000});f.binding.setFaultHooks({});return {...f,source,job:done};}
await check('old cache write failure now preserves completed capture and auditable warning',async()=>{
 let injected=0;const f=await fixture(()=>({beforeCall({statements}){if(!injected&&statements.some(s=>s.params[0]==='own:view:dramabox:cumulative')){injected++;const e=new Error('SYNTHETIC_CACHE_WRITE_FAILURE');e.code='SYNTHETIC_CACHE_WRITE_FAILURE';throw e;}}}));
 try{const meta=await f.store.get('own:meta:dramabox'),board=await f.store.board('dramabox',{limit:21});assert.equal(injected,1);assert.equal(f.job.status,'completed');assert.equal(meta.last_status,'success');assert.ok(f.job.observed_at);assert.equal(f.job.projection_ready,false);assert.ok(f.job.projection_warnings.some(w=>w.phase==='write'&&w.code==='SYNTHETIC_CACHE_WRITE_FAILURE'));assert.equal(board.rows.length,21);const backoff=f.db.prepare("SELECT key,value FROM ranking_state WHERE key GLOB '*backoff*'").all();assert.ok(backoff.every(x=>!JSON.parse(x.value).failures));return {status:f.job.status,meta_status:meta.last_status,observed_at:f.job.observed_at,warning:f.job.projection_warnings,backoff};}finally{f.db.close();}
});
await check('catalog maintenance cleanup failure cannot reverse committed success',async()=>{
 let injected=0;const prefix=await chunkPrefixFor('own:catalog:dramabox'),f=await fixture(()=>({beforeCall({statements}){if(!injected&&statements.some(s=>s.sql.startsWith('SELECT key FROM ranking_state WHERE key>=?')&&s.params[0]===prefix)){injected++;const e=new Error('synthetic prune failure');e.code='SYNTHETIC_PRUNE_FAILURE';throw e;}}}));
 try{assert.equal(injected,1);assert.equal(f.job.status,'completed');assert.equal((await f.store.get('own:meta:dramabox')).last_status,'success');assert.ok(f.job.maintenance_warnings.some(w=>w.phase==='catalog_prune'));return {warning:f.job.maintenance_warnings,status:f.job.status};}finally{f.db.close();}
});
await check('latch cleanup failure is an auditable warning without covering success',async()=>{
 let injected=0;const f=await fixture(()=>({beforeCall({statements}){if(!injected&&statements.some(s=>s.sql.startsWith('DELETE FROM ranking_state WHERE key=? AND json_extract')&&s.params[0]==='own:projection-build:dramabox')){injected++;const e=new Error('synthetic latch cleanup failure');e.code='SYNTHETIC_LATCH_CLEANUP';throw e;}}}));
 try{assert.equal(injected,1);assert.equal(f.job.status,'completed');assert.ok(f.job.projection_warnings.some(w=>w.phase==='cleanup'));assert.equal((await f.store.get('own:meta:dramabox')).last_status,'success');return {status:f.job.status,projection_ready:f.job.projection_ready,warning:f.job.projection_warnings};}finally{f.db.close();}
});
await check('all cold GETs and rejected POSTs remain zero-write and do not install triggers',async()=>{
 const f=memory(),responses=[];try{
  for(const [endpoint,expected]of [['contract',200],['overview',200],['storage',200],['scheduler',200],['board?platform=dramabox',200],['history?platform=dramabox',200],['job?id=missing',404]]){const response=await handleOwnedRequest(new Request('https://example.test/api/owned/'+endpoint),f.binding);responses.push({endpoint,status:response.status});assert.equal(response.status,expected);}
  const posts=[['jobs','{"platform":"dramabox"}',{},{}],['jobs','{"platform":"other"}',{}, {access:{localPreview:true}}],['jobs','{"platform":"dramabox","url":"https://bad.test"}',{}, {access:{localPreview:true}}],['scheduler/tick','{"clock":0}',{}, {access:{localPreview:true}}],['jobs','{',{}, {access:{localPreview:true}}],['jobs','{"platform":"dramabox"}',{Origin:'https://bad.test'}, {access:{localPreview:true}}]];
  for(const [endpoint,body,headers,options]of posts){const response=await handleOwnedRequest(new Request('https://example.test/api/owned/'+endpoint,{method:'POST',headers:{'Content-Type':'application/json',...headers},body}),f.binding,options);assert.ok([400,403].includes(response.status));responses.push({endpoint:'POST '+endpoint,status:response.status});}
  const metrics=f.binding.snapshotMetrics();assert.equal(metrics.sqlite_committed_total_changes,0);assert.equal(f.db.prepare('SELECT count(*) AS n FROM ranking_state').get().n,0);assert.equal(f.db.prepare("SELECT count(*) AS n FROM sqlite_master WHERE type='trigger' AND name GLOB 'owned_projection_*'").get().n,0);return {responses,total_changes:metrics.sqlite_committed_total_changes};
 }finally{f.db.close();}
});
async function mutatedArchive(name,mutate,{forced=false}={}){await check(name,async()=>{
 const f=await fixture();try{assert.equal(f.job.status,'completed');let board=await f.store.board('dramabox');const obs=board.observation_id,key='own:discovery-pass:dramabox:'+board.coverage.discovery_pass_id;
  if(forced){const value=await f.store.raw(key);await writeLogicalRecords(f.binding,[{key,value,inlineBytes:0}],{finalKeys:[key]});f.source.setAt(f.source.clock()+30000);const owner=(await createOwnedJob(f.store,'dramabox',{clock:f.source.clock})).job;assert.equal(await f.store.buildLatestProjection('dramabox',obs,board.snapshot_id,owner,{clock:f.source.clock}),true);}
  const meta=await f.store.get('own:meta:dramabox');await mutate(f,key,board);assert.equal(await f.store.get('own:projection:dramabox'),null);let a,b;try{await f.store.board('dramabox');}catch(e){a=e.message;}try{await f.store.board('dramabox',{limit:21});}catch(e){b=e.message;}assert.ok(a);assert.ok(b);assert.equal((await f.store.get('own:meta:dramabox')).current_observation_id,meta.current_observation_id);return {default_error:a,fallback_error:b,formal_pointer_preserved:true};
 }finally{f.db.close();}
});}
await mutatedArchive('missing discovery archive invalidates default cache and full fallback rejects',async(f,key)=>{f.db.prepare('DELETE FROM ranking_state WHERE key=?').run(key);});
await mutatedArchive('corrupt physical discovery root cannot be hidden by cache',async(f,key)=>{const value=JSON.parse(f.db.prepare('SELECT value FROM ranking_state WHERE key=?').get(key).value);value.hash='0'.repeat(64);f.db.prepare('UPDATE ranking_state SET value=? WHERE key=?').run(JSON.stringify(value),key);},{forced:true});
await mutatedArchive('missing discovery chunk invalidates header and rejects complete version',async(f,key)=>{const root=JSON.parse(f.db.prepare('SELECT value FROM ranking_state WHERE key=?').get(key).value),mapping=await f.store.get('own:chunk-owner9:'+root.logical_key_hash);assert.ok(mapping.protected);f.db.prepare('DELETE FROM ranking_state WHERE key=?').run(mapping.live_keys[0]);},{forced:true});
await mutatedArchive('self-consistent archive hash with changed exact scope is rejected',async(f,key)=>{const value=await f.store.raw(key),{hash,...core}=value;core.discovery.seen_ids=core.discovery.seen_ids.slice(1);await f.store.set(key,{...core,hash:sha(core)});});
await mutatedArchive('changed observation scope version cannot use old derived rows',async(f,_key,board)=>{const key='own:observation:dramabox:'+board.observation_id,value=await f.store.raw(key);value.coverage.scope_version='0'.repeat(64);await f.store.set(key,value);});
await check('non-top-twenty corrupt formal content remains a hard failure',async()=>{
 const f=await fixture();try{const b=await f.store.board('dramabox'),snapshot=await f.store.raw('own:snapshot:'+b.snapshot_id),index=await f.store.raw(snapshot.content_index_ref),key=index.refs[0],value=await f.store.raw(key);value.row.original_title+=' BROKEN';f.db.prepare('UPDATE ranking_state SET value=? WHERE key=?').run(JSON.stringify(value),key);await assert.rejects(f.store.board('dramabox'),/作品静态引用|计数快照/);f.source.setAt(f.source.clock()+30000);const owner=(await createOwnedJob(f.store,'dramabox',{clock:f.source.clock})).job;await assert.rejects(f.store.buildLatestProjection('dramabox',b.observation_id,b.snapshot_id,owner,{clock:f.source.clock}),/作品静态引用|计数快照/);return {get_rejected:true,projection_build_formal_read_rejected:true};}finally{f.db.close();}
});
await check('large discovery can register protected owner after kind fix',async()=>{
 const f=memory();try{const id='synthetic-discovery',body={version:8,platform:'dramabox',id,discovery:{complete:true,seen_ids:Array.from({length:3000},(_,i)=>'dramabox:en:'+String(42090000000+i)),pages:Object.fromEntries(Array.from({length:250},(_,i)=>['https://www.dramabox.com/browse/0/'+(i+1),{page:i+1,note:'offline directory evidence only'}]))}},value={...body,hash:sha(body)},key='own:discovery-pass:dramabox:'+id;await f.store.set(key,value);const physical=JSON.parse(f.db.prepare('SELECT value FROM ranking_state WHERE key=?').get(key).value),mapping=await f.store.get('own:chunk-owner9:'+physical.logical_key_hash);assert.deepEqual(await f.store.get(key),value);assert.equal(mapping.platform,'dramabox');assert.equal(mapping.protected,true);return {logical_bytes:Buffer.byteLength(JSON.stringify(value)),protected_owner:true};}finally{f.db.close();}
});
await check('shared discovery validator accepts valid backup and rejects changed archive scope',async()=>{
 const f=await fixture(),files=fs.mkdtempSync(path.join(dir,'backup-closure-'));try{const valid=path.join(files,'valid.sqlite');await sqliteBackup(f.db,valid);const checks=validateDatabase(valid),board=await f.store.board('dramabox'),key='own:discovery-pass:dramabox:'+board.coverage.discovery_pass_id,value=await f.store.raw(key),{hash,...core}=value;core.discovery.seen_ids=core.discovery.seen_ids.slice(1);await f.store.set(key,{...core,hash:sha(core)});const corrupt=path.join(files,'changed-scope.sqlite');await sqliteBackup(f.db,corrupt);let message;try{validateDatabase(corrupt);}catch(e){message=e.message;}assert.ok(message);assert.match(message,/发现范围|作品集合/);return {valid_backup:checks,changed_scope_rejected:message,files};}finally{f.db.close();}
});
await check('trigger-inclusive changes model accepts positives and still rejects owner zero',async()=>{
 const f=memory(),base=f.binding,mapResult=r=>r?.meta?{...r,meta:{...r.meta,changes:r.meta.changes>0?r.meta.changes+2:0}}:r;
 function wrap(stmt){const bind=stmt.bind.bind(stmt),run=stmt.run.bind(stmt);stmt.bind=(...args)=>wrap(bind(...args));stmt.run=async()=>mapResult(await run());return stmt;}
 const binding={prepare:sql=>wrap(base.prepare(sql)),batch:async stmts=>(await base.batch(stmts)).map(mapResult)},store=new OwnedStore(binding),at=Date.parse('2026-10-15T06:00:00Z');
 try{const c=await createSyntheticCohort(path.join(dir,'source'),{count:25,readAt:at}),owner=(await createOwnedJob(store,'dramabox',{clock:()=>at})).job,capture=await store.capture(c,at,owner,{clock:()=>at});assert.equal(capture.projection_ready,true);const old=(await store.get('own:meta:dramabox')).current_observation_id;await assert.rejects(store.capture(c,at+180000,owner,{clock:()=>at+180000}),/写入权|代际/);assert.equal((await store.get('own:meta:dramabox')).current_observation_id,old);return {positive_trigger_changes_accepted:true,zero_guard_rejected:true,not_actual_D1:true};}finally{f.db.close();}
});
const report={created_at:new Date().toISOString(),freeze_manifest_sha256:'a3434d91bf9262b23bce9da54fee34be0b9c8b2c1a58bc7c57a8fe22a26d7da5',checks:results.length,passed:results.filter(r=>r.passed).length,results,scope:'isolated synthetic Node SQLite incremental review; not actual D1; no production DB/source requests/browser/cloud',network_requests:0};
fs.writeFileSync(path.join(dir,only?'incremental-results-'+only.toLowerCase().replace(/[^a-z0-9]+/g,'-')+'.json':'incremental-results.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report));if(report.passed!==report.checks)process.exitCode=1;

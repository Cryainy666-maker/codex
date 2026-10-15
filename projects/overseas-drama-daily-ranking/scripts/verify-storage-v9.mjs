import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {DatabaseSync} from 'node:sqlite';
import {performance} from 'node:perf_hooks';
import {OwnedStore,renderBoardModel} from '../app/lib/owned-store.mjs';
import {createOwnedJob} from '../app/lib/owned-engine.mjs';
import {projectionIntegrityAvailable} from '../app/lib/projection-integrity.mjs';
import {validateDatabase,backupData,restoreData} from './data-backup.mjs';
import {createStrictD1Binding} from './testing/strict-d1-binding.mjs';
import {createSyntheticCohort} from './testing/synthetic-cohort.mjs';

const root=path.dirname(path.dirname(fileURLToPath(import.meta.url))),base=path.join(root,'data','storage-v9-verification');
await fs.mkdir(base,{recursive:true});const runDir=await fs.mkdtemp(path.join(base,'run-')),dataDir=path.join(runDir,'active');await fs.mkdir(dataDir);
const file=path.join(dataDir,'dramapulse.sqlite'),db=new DatabaseSync(file);db.exec('CREATE TABLE ranking_state(key TEXT PRIMARY KEY NOT NULL,value TEXT NOT NULL)');
const binding=createStrictD1Binding(db),store=new OwnedStore(binding),at=Date.parse('2026-10-15T12:00:00Z'),results=[],observations=[],measurements=[];
const compact=()=>{const {trace,sql_shapes,...value}=binding.snapshotMetrics();return value;};
const wire=value=>JSON.parse(JSON.stringify(value));
async function check(name,fn){const start=performance.now();try{const evidence=await fn();results.push({name,passed:true,elapsed_ms:performance.now()-start,...(evidence?{evidence}:{})});}catch(error){results.push({name,passed:false,error:error.stack});}}
async function makeOwner(time){const made=await createOwnedJob(store,'dramabox',{clock:()=>time});assert.ok(made.job);return made.job;}
let current,owner,model;
await check('3000 complete identities survive four observed windows and guarded atomic publication',async()=>{
 for(const [hours,delta]of [[168,()=>0],[24,i=>1000+i*2],[1,i=>2000+i*3],[0,i=>3000+i*4]]){
  const time=at-hours*3600000,cohort=await createSyntheticCohort(root,{readAt:time,counterDelta:delta,uniqueTitles:true,languageFor:i=>i===123?'SPANISH':'ENGLISH'}),job=await makeOwner(time);
  binding.resetMetrics();const start=performance.now(),capture=await store.capture(cohort,time,job,{clock:()=>time});
  assert.equal(capture.projection_ready,true);assert.equal(capture.snapshot.rows.length,3000);observations.push(capture.observation);
  measurements.push({step:'capture_'+hours+'h',elapsed_ms:performance.now()-start,metrics:compact()});await store.finish(job,time);current=capture;
 }
 owner=await makeOwner(at+60000);model=await store.board('dramabox',{_returnModel:true});assert.equal(model.decorated.length,3000);
 const counts=db.prepare('SELECT max(length(CAST(value AS BLOB))) AS largest_value,count(*) AS physical_records FROM ranking_state').get();assert.ok(counts.largest_value<128*1024);
 return {cohort:3000,observations:observations.length,...counts};
});
await check('all four default views equal a complete persisted-cohort calculation',async()=>{
 for(const sort of ['cumulative','1h','24h','168h']){
  binding.resetMetrics();const start=performance.now(),actual=await store.board('dramabox',{sort}),expected=renderBoardModel(model,{sort});
  const omitTransient=({meta,history,...value})=>value;assert.deepEqual(wire(omitTransient(actual)),wire(omitTransient(expected)));
  assert.equal(actual.rows.length,20);assert.equal(actual.candidate_count,3000);assert.equal(actual.ranking_completeness.complete_platform_top20,false);
  if(sort!=='cumulative')assert.equal(actual.eligible_count,3000);
  const metrics=compact();assert.equal(metrics.sqlite_committed_total_changes,0);measurements.push({step:'warm_'+sort,elapsed_ms:performance.now()-start,metrics});
 }
});
await check('one-hour, day and week values use distinct actual per-work clocks without interpolation',async()=>{
 for(const [sort,factor,constant,index]of [['1h',1,1000,2],['24h',2,2000,1],['168h',4,3000,0]]){
  const board=await store.board('dramabox',{sort}),row=board.rows[0],i=Number(row.work_id)-42090000000,growth=row[sort==='1h'?'growth_1h':sort==='24h'?'growth_24h':'growth_168h'];
  assert.equal(growth.value,constant+i*factor);assert.equal(growth.baseline_observation_id,observations[index].id);assert.equal(growth.window_hours,Number(sort.slice(0,-1)));assert.equal(row.source_read_at,current.observation.row_times[row.id]);
 }
});
await check('search beyond twentieth and language filtering preserve full-cohort denominators',async()=>{
 const target='Capacity Story 0123',searched=await store.board('dramabox',{sort:'1h',search:target}),spanish=await store.board('dramabox',{sort:'24h',language:'es'});
 assert.equal(searched.rows.length,1);assert.equal(searched.rows[0].original_title,target);assert.equal(searched.rows[0].growth_1h.value,1123);assert.equal(spanish.rows.length,1);assert.equal(spanish.rows[0].language,'es');
 for(const board of [searched,spanish]){assert.equal(board.candidate_count,3000);assert.equal(board.ranking_completeness.declared_scope_count,3000);assert.equal(board.ranking_completeness.window_eligible_count,3000);assert.equal(board.filtered_count,1);}
 const old=await store.board('dramabox',{sort:'1h',observationId:observations[0].id});assert.equal(old.rows.length,0);assert.equal(old.candidate_count,3000);
});
await check('verified links are read again and changed first-episode addresses lose verification immediately',async()=>{
 const board=await store.board('dramabox'),row=board.rows[0],entry={status:'verified',work_id:row.work_id,original_title:row.original_title,language:row.language,url:row.episode_metadata.actual_href,kind:'platform_episode',playback_verified:false};
 await store.saveLinks([{row,entry}]);assert.equal((await store.board('dramabox')).rows[0].entry.url,entry.url);
 await store.saveLinks([{row,entry:{...entry,url:entry.url+'?wrong=1'}}]);assert.equal((await store.board('dramabox')).rows[0].entry,null);await store.saveLinks([{row,entry:{...entry,status:'unverified'}}]);
});
await check('tampering with a non-top-twenty static dependency invalidates the header and rejects the full version',async()=>{
 const snapshot=await store.raw('own:snapshot:'+current.snapshot.id),index=await store.raw(snapshot.content_index_ref),key=index.refs[10],original=db.prepare('SELECT value FROM ranking_state WHERE key=?').get(key).value,value=JSON.parse(original);value.row.original_title+=' BROKEN';
 db.prepare('UPDATE ranking_state SET value=? WHERE key=?').run(JSON.stringify(value),key);assert.equal(await store.get('own:projection:dramabox'),null);await assert.rejects(store.board('dramabox'),/作品静态引用|计数快照/);
 db.prepare('UPDATE ranking_state SET value=? WHERE key=?').run(original,key);assert.equal(await store.buildLatestProjection('dramabox',current.observation.id,current.snapshot.id,owner,{clock:()=>at+60000}),true);
});
await check('missing non-displayed snapshot block invalidates cached rankings and cannot silently shrink the cohort',async()=>{
 const rootValue=JSON.parse(db.prepare('SELECT value FROM ranking_state WHERE key=?').get('own:snapshot:'+current.snapshot.id).value),mapping=await store.get('own:chunk-owner9:'+rootValue.logical_key_hash),key=mapping.live_keys.find(key=>key.includes(':leaf:')),original=db.prepare('SELECT value FROM ranking_state WHERE key=?').get(key).value;
 db.prepare('DELETE FROM ranking_state WHERE key=?').run(key);assert.equal(await store.get('own:projection:dramabox'),null);await assert.rejects(store.board('dramabox'),/missing chunk/);
 db.prepare('INSERT INTO ranking_state(key,value) VALUES(?,?)').run(key,original);assert.equal(await store.buildLatestProjection('dramabox',current.observation.id,current.snapshot.id,owner,{clock:()=>at+60000}),true);
});
await check('a change after complete calculation cannot republish a stale view',async()=>{
 const original=OwnedStore.prototype.board,invalidKey='own:invalid:'+current.snapshot.id;let armed=true;
 OwnedStore.prototype.board=async function(platform,options){const result=await original.call(this,platform,options);if(armed&&options?._returnModel){armed=false;db.prepare('INSERT INTO ranking_state(key,value) VALUES(?,?)').run(invalidKey,JSON.stringify({reason:'offline race injection'}));}return result;};
 try{assert.equal(await store.buildLatestProjection('dramabox',current.observation.id,current.snapshot.id,owner,{clock:()=>at+60000}),false);assert.equal(await store.get('own:projection:dramabox'),null);assert.equal((await store.board('dramabox')).rows.length,0);}
 finally{OwnedStore.prototype.board=original;db.prepare('DELETE FROM ranking_state WHERE key=?').run(invalidKey);}
 assert.equal(await store.buildLatestProjection('dramabox',current.observation.id,current.snapshot.id,owner,{clock:()=>at+60000}),true);
});
await check('missing protection forces a complete read and repair clears old caches and in-flight latches',async()=>{
 db.exec('DROP TRIGGER owned_projection_update_v9');assert.equal(await projectionIntegrityAvailable(binding),false);binding.resetMetrics();assert.equal((await store.board('dramabox')).rows.length,20);assert.equal(compact().sqlite_committed_total_changes,0);
 await store.set('own:test:repair',{ok:true});assert.equal(await projectionIntegrityAvailable(binding),true);assert.equal(await store.get('own:projection:dramabox'),null);
 assert.equal(await store.buildLatestProjection('dramabox',current.observation.id,current.snapshot.id,owner,{clock:()=>at+60000}),true);
});
await check('backup validation covers bounded storage, index clocks and full reference closure',async()=>{
 const validation=validateDatabase(file);assert.equal(validation.storage_version,9);assert.ok(validation.records>6000);return validation;
});
db.close();
await check('v9 consistent backup restores all identities with automation disabled',async()=>{
 const archive=path.join(runDir,'backup.sqlite'),restored=path.join(runDir,'restored'),receipt=await backupData(dataDir,archive);assert.equal(receipt.application_version,11);assert.equal(receipt.storage_version,9);await restoreData(restored,archive);
 const restoredDb=new DatabaseSync(path.join(restored,'dramapulse.sqlite'));try{const restoredStore=new OwnedStore(createStrictD1Binding(restoredDb)),board=await restoredStore.board('dramabox',{sort:'168h'});assert.equal(board.candidate_count,3000);assert.equal(board.rows.length,20);assert.equal((await restoredStore.get('own:official:schedule')).enabled,false);}finally{restoredDb.close();}
});
const report={checks:results.length,passed:results.filter(result=>result.passed).length,results,measurements,runDir,synthetic:true,network_requests:0,actual_cloud_runtime_verified:false,live_all_platform_hour_day_week_proven:false};
await fs.writeFile(path.join(runDir,'verification.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));if(results.some(result=>!result.passed))process.exitCode=1;

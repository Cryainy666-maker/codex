import {SOURCES} from './source-registry.mjs';
import {SCHEDULE_KEY,normalizeOfficialSchedule,validateScheduleSources,schedulableSources} from './schedule-policy.mjs';
const key=SCHEDULE_KEY,day=86400000,dailyAnchor=5*3600000+10*60000;
export function scheduleSlot(source,at){const interval=source.schedule_interval_seconds?source.schedule_interval_seconds*1000:source.growth_supported?600000:day,anchor=source.growth_supported?0:dailyAnchor,slot=Math.floor((at-anchor)/interval);return {platform:source.id,slot,interval_seconds:interval/1000,planned_at:new Date(anchor+slot*interval).toISOString(),next_at:new Date(anchor+(slot+1)*interval).toISOString(),key:'own:schedule-slot:'+source.id+':'+interval+':'+slot};}
export async function officialSchedule(store){return normalizeOfficialSchedule(await store.get(key));}
export async function configureOfficialSchedule(store,enabled,at=Date.now(),sourceIds){
 if(typeof enabled!=='boolean')throw new Error('自动采集开关无效');
 const previous=await officialSchedule(store),source_ids=validateScheduleSources(sourceIds===undefined?previous.source_ids:sourceIds,{enabled}),time=new Date(at).toISOString(),value={version:8,enabled,source_ids,timezone:'Asia/Shanghai',integer_interval_seconds:600,directory_daily_time:'13:10',third_party_updates:false,updated_at:time},statements=[store.statement(key,value)],changed=JSON.stringify(previous.source_ids)!==JSON.stringify(source_ids);
 if(!enabled||changed||!previous.enabled){
  const reason=!enabled?'schedule_paused':'schedule_sources_changed',message=!enabled?'官方自动采集已暂停；未完成采集已终止，历史已保留':'自动采集平台已变更；上一轮未完成的自动采集已终止，历史已保留';
  const pending="json_extract(j.value,'$.mode')='scheduled' AND json_extract(j.value,'$.status') IN ('queued','running','partial')";
  statements.push(
   store.db.prepare("DELETE FROM ranking_state WHERE key LIKE 'own:lease:%' AND EXISTS (SELECT 1 FROM ranking_state j WHERE j.key LIKE 'own:job:%' AND "+pending+" AND ranking_state.key='own:lease:'||json_extract(j.value,'$.platform') AND json_extract(ranking_state.value,'$.token')=json_extract(j.value,'$.token'))").bind(),
   store.db.prepare("DELETE FROM ranking_state WHERE key LIKE 'own:active:%' AND EXISTS (SELECT 1 FROM ranking_state j WHERE j.key LIKE 'own:job:%' AND "+pending+" AND ranking_state.key='own:active:'||json_extract(j.value,'$.platform') AND ranking_state.value=json_quote(json_extract(j.value,'$.id')))").bind(),
   store.db.prepare("UPDATE ranking_state SET value=json_remove(json_set(value,'$.status','failed','$.error',?,'$.cancel_reason',?,'$.completed_at',?,'$.updated_at',?),'$.token','$.catalog_checkpoint','$.catalog_checkpoint_ref') WHERE key LIKE 'own:job:%' AND json_extract(value,'$.mode')='scheduled' AND json_extract(value,'$.status') IN ('queued','running','partial')").bind(message,reason,time,time),
   store.db.prepare("UPDATE ranking_state SET value=json_set(value,'$.status','failed','$.error',?,'$.finished_at',?) WHERE (key LIKE 'own:schedule-slot:%' OR key='own:schedule:last') AND EXISTS (SELECT 1 FROM ranking_state j WHERE j.key='own:job:'||json_extract(ranking_state.value,'$.job_id') AND json_extract(j.value,'$.cancel_reason')=? AND json_extract(j.value,'$.updated_at')=?)").bind(message,time,reason,time)
  );
 }
 await store.db.batch(statements);return value;
}
export async function scheduleStatus(store,kind='cloud',at=Date.now()){
 const config=await officialSchedule(store),available=schedulableSources(),enabled=available.filter(s=>config.source_ids.includes(s.id)),states=await store.multi(enabled.flatMap(s=>['own:source-backoff:'+s.id,'own:source-budget:'+s.id,scheduleSlot(s,at).key])),sources=enabled.map(s=>{const slot=scheduleSlot(s,at),backoff=states.get('own:source-backoff:'+s.id),retry=backoff?.next_retry_at?Date.parse(backoff.next_retry_at):0,blocked=Date.parse(states.get('own:source-budget:'+s.id)?.blocked_until)||0,earliest=states.has(slot.key)?Date.parse(slot.next_at):at,next=new Date(Math.max(earliest,retry,blocked)).toISOString();return {...slot,next_at:next,next_due_at:next,next_retry_at:backoff?.next_retry_at||null,restricted_until:blocked>at?new Date(blocked).toISOString():null,consecutive_failures:backoff?.consecutive_failures||0,name:s.name,kind:s.growth_supported?'exact_counter':'directory'};}),last=await store.get('own:schedule:last');
 return {version:8,kind,enabled:config.enabled,source_ids:config.source_ids,available_sources:available.map(s=>({id:s.id,name:s.name,interval_seconds:scheduleSlot(s,at).interval_seconds})),config_error:config.config_error||null,legacy_version:config.legacy_version||null,interval_seconds:600,integer_interval_seconds:600,directory_daily_time:'13:10',timezone:config.timezone,next_at:config.enabled?sources.map(s=>s.next_at).sort()[0]||null:null,sources:sources.map(({key,...s})=>s),last_run:last,trigger:kind==='local'?'本机独立进程执行；多源排队和退避可能延后':'需关联的新官方云端计划触发',persistent_across_restart:true,third_party_updates:false};
}
export async function dueScheduleSlots(store,at=Date.now()){
 const config=await officialSchedule(store);if(!config.enabled)return [];
 const slots=schedulableSources().filter(s=>config.source_ids.includes(s.id)).map(s=>scheduleSlot(s,at)),existing=await store.multi([...slots.map(s=>s.key),...slots.map(s=>'own:source-backoff:'+s.platform),...slots.map(s=>'own:source-budget:'+s.platform)]);return slots.filter(s=>!existing.has(s.key)&&(!existing.get('own:source-backoff:'+s.platform)?.next_retry_at||Date.parse(existing.get('own:source-backoff:'+s.platform).next_retry_at)<=at)&&(!existing.get('own:source-budget:'+s.platform)?.blocked_until||Date.parse(existing.get('own:source-budget:'+s.platform).blocked_until)<=at));
}
export async function clearSourceBackoff(store,job,at){await store.statement('own:source-backoff:'+job.platform,{consecutive_failures:0,next_retry_at:null,last_success_at:new Date(at).toISOString()},false,job,at).run();}
export async function failSourceBackoff(store,job,at){
 if(job.mode!=='scheduled'||job.stage!=='catalog'||job.observed_at)return;
 const previous=await store.get('own:source-backoff:'+job.platform),failures=(previous?.consecutive_failures||0)+1,minutes=Math.min(60,10*2**Math.min(3,failures-1));
 await store.statement('own:source-backoff:'+job.platform,{consecutive_failures:failures,next_retry_at:new Date(at+minutes*60000).toISOString(),last_failure_at:new Date(at).toISOString(),last_job_id:job.id,error:job.error||null},false,job,at).run();
}
export async function reserveScheduleSlots(store,job,slots,at=Date.now()){
 const config=await officialSchedule(store);
 if(!config.enabled||slots.some(slot=>!config.source_ids.includes(slot.platform)||!schedulableSources().some(source=>source.id===slot.platform)))throw new Error('来源未选入自动采集，拒绝预定');
 if(!slots.length)return;await store.db.batch([...slots.map(s=>store.statement(s.key,{...s,job_id:job.id,status:'queued',claimed_at:new Date(at).toISOString()},true,job,at)),store.statement('own:schedule:last',{job_id:job.id,status:job.status,started_at:job.started_at,platforms:job.platforms,mode:'official_schedule'},false,job,at)]);
}
export async function recordScheduledRun(store,job,at=Date.now()){
 if(job.mode!=='scheduled'||!job.scheduled_slots||!(await officialSchedule(store)).enabled||!await store.claimedWriter(job,at))return;
 const statements=[];for(const result of job.results||[]){const slot=job.scheduled_slots.find(s=>s.platform===result.platform);if(slot)statements.push(store.db.prepare("UPDATE ranking_state SET value=? WHERE key=? AND json_extract(value,'$.job_id')=?").bind(JSON.stringify({...slot,job_id:job.id,status:result.status,observed_at:result.observed_at,error:result.error,finished_at:new Date(at).toISOString()}),slot.key,job.id));}
 const last={job_id:job.id,status:job.status,started_at:job.started_at,completed_at:job.completed_at||null,platforms:job.platforms,results:job.results||[],failed_sources:job.failed_sources||0,mode:'official_schedule'};
 statements.push(store.db.prepare("UPDATE ranking_state SET value=? WHERE key=? AND json_extract(value,'$.job_id')=?").bind(JSON.stringify(last),'own:schedule:last',job.id));if(statements.length)await store.db.batch(statements);
}

import {calendarPeriod,calendarDate,shiftCalendarDate,calendarMidnight,weekMonday,calendarWeek,observationReadingBounds,boundaryObservationEligible,pickCalendarObservations,calendarGrowth,CALENDAR_POLICY,CALENDAR_TIMEZONE,BOUNDARY_TOLERANCE_MS} from './calendar-period.mjs';
import {renderBoardModel} from './owned-store.mjs';
import {retentionWindow,retentionSelection} from './retention-window.mjs';
const MAX_METADATA=20000,PAGE=256,MAX_CANDIDATES=128;
const summary=o=>o?{id:o.id,snapshot_id:o.snapshot_id,observed_at:o.observed_at,at_ms:o.at_ms,field_start_at:new Date(observationReadingBounds(o).min_ms).toISOString(),field_end_at:new Date(observationReadingBounds(o).max_ms).toISOString()}:null;
const stable=map=>JSON.stringify([...map].sort(([a],[b])=>a.localeCompare(b)));
const complete=o=>o.coverage?.read_complete===true||o.coverage?.declared_scope_complete===true;
const metaBoundary=(o,b,at)=>!o.invalid_reason&&Number.isFinite(o.min_ms)&&Number.isFinite(o.max_ms)&&o.at_ms<=at&&o.min_ms>=b&&o.max_ms<=b+BOUNDARY_TOLERANCE_MS;
const order=(a,b)=>a.max_ms-b.max_ms||a.at_ms-b.at_ms||a.id.localeCompare(b.id);
const legacyClockSql="json_extract(o.value,'$.storage_version')=7 AND json_type(o.value,'$.row_time_min_ms') IS NULL AND json_type(o.value,'$.row_time_max_ms') IS NULL AND json_type(o.value,'$.range_ref') IS NULL AND json_type(o.value,'$.clock_index_ref') IS NULL AND json_type(o.value,'$.min_reader') IS NULL AND json_type(o.value,'$.reading_schema') IS NULL AND r.key IS NULL";
const legacyObservation=o=>o?.storage_version===7&&['row_time_min_ms','row_time_max_ms','range_ref','clock_index_ref','min_reader','reading_schema'].every(key=>!Object.hasOwn(o,key));
async function selectedObservation(store,metadata){
 const observation=metadata.loaded_observation||await store.get(metadata.key);
 if(!observation)throw new Error('日历边界正式观测缺失');
 if(!Object.hasOwn(observation,'coverage')&&legacyObservation(observation)){
  const snapshot=await store.get('own:snapshot:'+observation.snapshot_id);
  if(!snapshot||snapshot.platform!==observation.platform)throw new Error('旧日历观测快照缺失或身份不符');
  return {...observation,coverage:snapshot.coverage};
 }
 return observation;
}
export async function calendarMetadata(store,platform,from,to){
 const prefix='own:observation:'+platform+':';let after='',records=[],scanned=0;
 for(;;){
  const rows=(await store.db.prepare("SELECT o.key,json_extract(o.value,'$.id') AS id,json_extract(o.value,'$.snapshot_id') AS snapshot_id,json_extract(o.value,'$.observed_at') AS observed_at,json_extract(o.value,'$.at_ms') AS at_ms,json_extract(o.value,'$.candidate_count') AS candidate_count,json_extract(o.value,'$.row_time_min_ms') AS root_min,json_extract(o.value,'$.row_time_max_ms') AS root_max,json_extract(o.value,'$.range_ref') AS range_ref,r.key AS range_key,r.value AS range_value,i.value AS invalid_value FROM ranking_state o LEFT JOIN ranking_state r ON r.key='own:observation-range:'||substr(o.key,length('own:observation:')+1) LEFT JOIN ranking_state i ON i.key='own:invalid:'||json_extract(o.value,'$.snapshot_id') WHERE o.key>=? AND o.key<? AND o.key>? AND ((COALESCE(json_extract(r.value,'$.max_ms'),json_extract(o.value,'$.row_time_max_ms'),json_extract(o.value,'$.at_ms'))>=? AND COALESCE(json_extract(r.value,'$.min_ms'),json_extract(o.value,'$.row_time_min_ms'),json_extract(o.value,'$.at_ms'))<=?) OR (json_extract(o.value,'$.range_ref') IS NOT NULL AND (r.key IS NULL OR json_extract(o.value,'$.range_ref')!=r.key)) OR ("+legacyClockSql+") OR (r.key IS NOT NULL AND (json_extract(o.value,'$.range_ref') IS NULL OR json_extract(r.value,'$.min_ms')!=json_extract(o.value,'$.row_time_min_ms') OR json_extract(r.value,'$.max_ms')!=json_extract(o.value,'$.row_time_max_ms')))) ORDER BY o.key LIMIT ?").bind(prefix,prefix+'\uffff',after,from,to,PAGE).all()).results||[];
  for(const row of rows){
   if(++scanned>MAX_METADATA)throw new Error('该日历范围或旧格式观测过多，请先离线整理历史');
   if(row.invalid_value){records.push({...row,min_ms:null,max_ms:null,invalid_reason:JSON.parse(row.invalid_value)?.reason||'已撤回'});continue;}
   const range=row.range_value?JSON.parse(row.range_value):null;let min=range?.min_ms??row.root_min,max=range?.max_ms??row.root_max,loaded_observation=null;
   const unknownLegacyClock=!range&&!row.range_ref&&min==null&&max==null;
   if(unknownLegacyClock){
    loaded_observation=await store.get(row.key);
    if(loaded_observation?.storage_version===undefined&&['range_ref','clock_index_ref','min_reader','reading_schema'].every(key=>!Object.hasOwn(loaded_observation,key))){records.push({...row,min_ms:null,max_ms:null,clock_unavailable:true,invalid_reason:'早期记录没有可验证的日历字段时钟'});continue;}
    if(!legacyObservation(loaded_observation))throw new Error('缺少日历观测时间索引，不属于可兼容旧格式');
    const bounds=observationReadingBounds(loaded_observation);if(!bounds||bounds.max_ms>row.at_ms)throw new Error('旧日历观测字段时间无效');min=bounds.min_ms;max=bounds.max_ms;
   }
   if(row.key!==prefix+row.id||!Number.isSafeInteger(row.at_ms)||Date.parse(row.observed_at)!==row.at_ms||!unknownLegacyClock&&(!Number.isFinite(min)||!Number.isFinite(max)||min>max||max>row.at_ms)||row.range_ref&&row.range_ref!==row.range_key||range&&(range.platform!==platform||range.observation_id!==row.id||range.min_ms!==row.root_min||range.max_ms!==row.root_max))throw new Error('日历观测时间索引损坏');
   if(max>=from&&min<=to)records.push({...row,min_ms:min,max_ms:max,loaded_observation,invalid_reason:row.invalid_value?JSON.parse(row.invalid_value)?.reason||'已撤回':null});
   if(records.length>MAX_METADATA)throw new Error('该日历范围观测过多，请缩小日期范围');
  }
  if(rows.length<PAGE)break;after=rows.at(-1).key;
 }
 return records;
}
async function firstValidated(store,candidates,boundary,at){
 if(candidates.length>MAX_CANDIDATES)throw new Error('边界观测过多，需缩小或检查重复采样');
 for(const metadata of candidates.sort(order)){
  const observation=await selectedObservation(store,metadata);
  if(!observation)throw new Error('日历边界正式观测缺失');
  if(!boundaryObservationEligible(observation,boundary,{at}))throw new Error('日历时间索引与完整观测不一致');
  if(complete(observation))return observation;
 }
 return null;
}
async function latestValidated(store,candidates,period,at){
 if(candidates.length>MAX_METADATA)throw new Error('本期观测过多');
 for(const metadata of candidates.sort((a,b)=>order(b,a))){
  const observation=await selectedObservation(store,metadata),range=observationReadingBounds(observation);
  if(!observation||!range||range.min_ms<period.start_ms||range.max_ms>=period.end_ms||observation.at_ms>at)throw new Error('本期最新观测与索引不一致');
  if(complete(observation))return observation;
 }
 return null;
}
async function nearest(store,platform,boundary){
 const prefix='own:observation:'+platform+':',items={};
 for(const direction of ['before','after']){
  const op=direction==='before'?'<=':'>=',orderBy=direction==='before'?'DESC':'ASC';
  const row=await store.db.prepare("SELECT json_extract(o.value,'$.id') AS id,json_extract(o.value,'$.observed_at') AS observed_at,json_extract(o.value,'$.row_time_max_ms') AS root_max,COALESCE(json_extract(o.value,'$.row_time_max_ms'),json_extract(o.value,'$.at_ms')) AS field_ms FROM ranking_state o WHERE o.key>=? AND o.key<? AND COALESCE(json_extract(o.value,'$.row_time_max_ms'),json_extract(o.value,'$.at_ms')) "+op+" ? AND NOT EXISTS (SELECT 1 FROM ranking_state i WHERE i.key='own:invalid:'||json_extract(o.value,'$.snapshot_id')) ORDER BY field_ms "+orderBy+",o.key ASC LIMIT 1").bind(prefix,prefix+'\uffff',boundary).first();
  items[direction]=row?{observation_id:row.id,field_at:row.root_max==null?null:new Date(row.field_ms).toISOString(),saved_at:row.observed_at,clock_basis:row.root_max==null?'save_time_only':'field_index_metadata',offset_seconds:row.root_max==null?null:(row.field_ms-boundary)/1000,metadata_hint_only:true}:null;
 }
 return items;
}
export async function calendarBoard(store,platform,{kind='day',date,weekStart,timezone=CALENDAR_TIMEZONE,at=Date.now(),search='',language='all',content='all',limit=20}={}){
 if(kind==='week'&&weekStart!==undefined&&weekMonday(weekStart)!==weekStart)throw new Error('week_start必须为周一');
 const retention=retentionSelection({kind,date:kind==='week'?weekStart:date,at}),period=calendarPeriod({kind,date:kind==='week'?weekStart:date,timezone,at}),revision=await store.raw('own:projection-revision:'+platform),metadata=retention.rank_allowed?await calendarMetadata(store,platform,period.start_ms,period.end_ms+BOUNDARY_TOLERANCE_MS):[];
 const start=period.future?null:await firstValidated(store,metadata.filter(o=>metaBoundary(o,period.start_ms,at)),period.start_ms,at);
 const end=period.future?null:period.ongoing?await latestValidated(store,metadata.filter(o=>!o.invalid_reason&&Number.isFinite(o.min_ms)&&Number.isFinite(o.max_ms)&&o.min_ms>=period.start_ms&&o.max_ms<period.end_ms&&o.at_ms<=at),period,at):await firstValidated(store,metadata.filter(o=>metaBoundary(o,period.end_ms,at)),period.end_ms,at);
 const picked=pickCalendarObservations([start,end].filter((o,i,a)=>o&&a.findIndex(v=>v?.id===o.id)===i),period,at),meta=await store.get('own:meta:'+platform);
 const endpointModel=end?await store.board(platform,{observationId:end.id,_current:end,_returnModel:true,_skipGrowth:true}):null;
 const startModel=start?await store.board(platform,{observationId:start.id,_current:start,_returnModel:true,_skipGrowth:true}):null;
 const startRows=new Map((startModel?.snapshot.rows||[]).map(row=>[row.id,row]));
 const decorated=(endpointModel?.decorated||[]).map(row=>({...row,period_growth:calendarGrowth(row,startRows.get(row.id),start,end,period,at)}));
 const empty={platform,meta:meta||null,current:{id:null,snapshot_id:null,observed_at:null},snapshot:{rows:[]},decorated:[],currentMin:0,currentMax:0};
 const model=endpointModel?{...endpointModel,decorated}:empty;
 const result=renderBoardModel(model,{sort:kind,search,language,content,limit,history:await store.history(platform)});
 const missing_boundaries=[...(!start?['start']:[]),...(!end?['end']:[])],nearest_samples={};
 for(const side of missing_boundaries)if(retention.rank_allowed)nearest_samples[side]=await nearest(store,platform,side==='start'?period.start_ms:period.end_ms);
 const calendar={...period,policy:CALENDAR_POLICY,measurement_label:'日历边界采样增长',official_calendar_exact:false,state:period.future?'future':period.ongoing?'in_progress':'completed',boundary_samples_complete:!!start&&!!end&&start.id!==end.id,missing_boundaries,reasons:picked.reasons,start:summary(start),end:summary(end),nearest_samples,cohort:{basis:'end_observation_snapshot',observation_id:end?.id||null,snapshot_id:end?.snapshot_id||null,scope_version:end?.coverage?.scope_version||null,candidate_count:endpointModel?.snapshot.rows.length||0,sampled_at:end?.observed_at||null},latest_age_seconds:picked.latest_age_seconds,needs_update:picked.needs_update,classification_basis:'current_verified_registry',source_statistics_updated_at:null};
 if(!end)result.baseline_status=period.future?'所选纽约日历周期尚未开始':period.ongoing?'本周期尚无完整结束观测；当前采集不能补回过去零点':'缺少美东结束零点后10分钟内的完整观测';
 else if(!start)result.baseline_status='缺少美东起始零点后10分钟内的完整观测';
 calendar.retention={state:retention.state,policy:retention.window.policy,from_date:retention.window.from_date,to_date:retention.window.to_date,rank_allowed:retention.rank_allowed,full_period_retained:retention.full_period_retained};
 if(!retention.rank_allowed){calendar.reasons=[...retention.reasons];result.baseline_status=retention.reasons.join('；');}
 result.calendar=calendar;result.ranking_completeness={...result.ranking_completeness,period_ended:period.complete,boundary_samples_complete:calendar.boundary_samples_complete,complete_sampled_scope_top20:calendar.boundary_samples_complete&&result.ranking_completeness.complete_captured_scope_top20,official_calendar_exact:false};
 result.comparison={...result.comparison,kind:'calendar',hours:period.hours,policy:CALENDAR_POLICY,tolerance_minutes:10,complete_top20:result.ranking_completeness.complete_sampled_scope_top20};result.coverage=end?.coverage||null;
 if(await store.raw('own:projection-revision:'+platform)!==revision)throw new Error('观测在读取中变化，请刷新日历榜');
 if(endpointModel?.links&&stable(await store.links(endpointModel.snapshot.rows))!==stable(endpointModel.links))throw new Error('入口核验在读取中变化，请刷新日历榜');
 return result;
}
export async function calendarAvailability(store,platform,{from,to,timezone=CALENDAR_TIMEZONE,at=Date.now()}={}){
 if(timezone!==CALENDAR_TIMEZONE)throw new Error('日历时区无效');
 const window=retentionWindow(at);from=from||window.from_date;to=to||window.to_date;
 const start=calendarMidnight(from),end=calendarMidnight(shiftCalendarDate(to,1)),days=Math.round((Date.parse(to+'T00:00Z')-Date.parse(from+'T00:00Z'))/86400000)+1;
 if(!Number.isSafeInteger(days)||days<1||days>62)throw new Error('日历索引每次最多查询62天');
 const revision=await store.raw('own:projection-revision:'+platform),retainedStart=Math.max(start,window.from_ms),retainedEnd=Math.min(end,window.until_ms),metadata=retainedStart<retainedEnd?await calendarMetadata(store,platform,retainedStart,retainedEnd+BOUNDARY_TOLERANCE_MS):[],dates=[],weeks=new Set();
 for(let i=0;i<days;i++){
  const date=shiftCalendarDate(from,i),period=calendarPeriod({date,at}),count=metadata.filter(o=>o.max_ms>=period.start_ms&&o.max_ms<period.end_ms&&o.at_ms<=at&&!o.invalid_reason).length;
  const retained=retentionSelection({date,at});dates.push({date,state:retained.state==='available'?(period.ongoing?'in_progress':'completed'):retained.state,saved_observation_count:retained.rank_allowed?count:0,start_boundary_candidate_count:retained.rank_allowed?metadata.filter(o=>metaBoundary(o,period.start_ms,at)).length:0,end_boundary_candidate_count:retained.rank_allowed?metadata.filter(o=>metaBoundary(o,period.end_ms,at)).length:0,verification:'metadata_candidates_only',complete_ranking_verified:false});weeks.add(weekMonday(date));
 }
 if(await store.raw('own:projection-revision:'+platform)!==revision)throw new Error('日历索引在读取中变化，请重试');
 return {timezone,policy:CALENDAR_POLICY,from,to,max_range_days:62,retention:window,uses_all_formal_history:true,recent_limit_applied:false,dates,weeks:[...weeks].map(date=>({week_start:date,week:calendarWeek(date),retention_state:retentionSelection({kind:'week',date,at}).state})),candidate_notice:'仅提示最近30个美东自然日内保存的观测及边界候选；过期与未采集分开。选择日榜/周榜后再完整校验，不保证可排名。'};
}


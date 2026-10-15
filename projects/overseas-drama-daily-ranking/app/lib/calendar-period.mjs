export const CALENDAR_TIMEZONE='America/New_York';
export const CALENDAR_POLICY='calendar-boundary-sampled-v1';
export const BOUNDARY_TOLERANCE_MS=10*60000;
const formatter=new Intl.DateTimeFormat('en-CA',{timeZone:CALENDAR_TIMEZONE,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});
function parts(at){if(!Number.isFinite(at))throw new Error('日历时点无效');return Object.fromEntries(formatter.formatToParts(at).filter(p=>p.type!=='literal').map(p=>[p.type,p.value]));}
export function calendarDate(at=Date.now()){const p=parts(at);return p.year+'-'+p.month+'-'+p.day;}
function parseCivilDate(value,minYear=1970){
 if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(value))throw new Error('日期格式应为YYYY-MM-DD');
 const [year,month,day]=value.split('-').map(Number),ms=Date.UTC(year,month-1,day);
 if(year<minYear||new Date(ms).toISOString().slice(0,10)!==value)throw new Error('日期无效');
 return ms;
}
export function parseCalendarDate(value){return parseCivilDate(value);}
export function shiftCalendarDate(date,days){if(!Number.isSafeInteger(days))throw new Error('日历偏移无效');return new Date(parseCalendarDate(date)+days*86400000).toISOString().slice(0,10);}
export function calendarMidnight(date){
 const target=parseCalendarDate(date);let guess=target+5*3600000;
 for(let n=0;n<4;n++){const p=parts(guess),wall=Date.UTC(Number(p.year),Number(p.month)-1,Number(p.day),Number(p.hour),Number(p.minute),Number(p.second)),delta=target-wall;if(delta===0)return guess;guess+=delta;}
 throw new Error('无法确定美东零点');
}
export function weekMonday(date){const ms=parseCalendarDate(date),weekday=new Date(ms).getUTCDay();return shiftCalendarDate(date,-((weekday+6)%7));}
export function isoWeekStart(value){
 const m=typeof value==='string'&&value.match(/^(\d{4})-W(\d{2})$/);if(!m)throw new Error('周格式应为YYYY-Www');
 const year=Number(m[1]),week=Number(m[2]);if(year<1970||week<1||week>53)throw new Error('周次无效');
 const first=weekMonday(m[1]+'-01-04'),result=shiftCalendarDate(first,(week-1)*7);
 if(calendarWeek(result)!==value)throw new Error('该年没有此周次');
 return result;
}
export function calendarWeek(date){
 // ISO week auxiliaries can precede the externally supported first date.
 const dayMs=86400000,ms=parseCivilDate(date,1969),weekday=new Date(ms).getUTCDay(),monday=ms-((weekday+6)%7)*dayMs,year=new Date(monday+3*dayMs).getUTCFullYear();
 const jan4=Date.UTC(year,0,4),first=jan4-((new Date(jan4).getUTCDay()+6)%7)*dayMs,week=Math.round((monday-first)/(7*dayMs))+1;
 return year+'-W'+String(week).padStart(2,'0');
}
export function calendarPeriod({kind='day',date,week,at=Date.now(),timezone=CALENDAR_TIMEZONE}={}){
 if(timezone!==CALENDAR_TIMEZONE||!['day','week'].includes(kind)||date!==undefined&&week!==undefined||kind==='day'&&week!==undefined)throw new Error('日历范围或时区无效');
 let startDate;if(kind==='week')startDate=week!==undefined?isoWeekStart(week):weekMonday(date===undefined?calendarDate(at):date);else startDate=date===undefined?calendarDate(at):date;
 const endDate=shiftCalendarDate(startDate,kind==='week'?7:1),startMs=calendarMidnight(startDate),endMs=calendarMidnight(endDate);
 return {policy:CALENDAR_POLICY,timezone,kind,date:startDate,week:kind==='week'?calendarWeek(startDate):null,week_starts_on:'monday',start_at:new Date(startMs).toISOString(),end_at:new Date(endMs).toISOString(),start_ms:startMs,end_ms:endMs,hours:(endMs-startMs)/3600000,tolerance_minutes:10,ongoing:at>=startMs&&at<endMs,future:at<startMs,complete:at>=endMs,label:kind==='week'?startDate+' 至 '+shiftCalendarDate(endDate,-1):startDate};
}
export function observationReadingBounds(observation){
 const values=Object.values(observation?.row_times||{}).map(Date.parse);
 for(const components of Object.values(observation?.read_components||{}))for(const component of components||[])values.push(Date.parse(component.trace?.response_completed_at));
 if(!values.length||values.some(v=>!Number.isFinite(v)))return null;
 return {min_ms:Math.min(...values),max_ms:Math.max(...values)};
}
export function boundaryObservationEligible(observation,boundary,{at=Date.now(),tolerance=BOUNDARY_TOLERANCE_MS}={}){
 const range=observationReadingBounds(observation);
 return !!range&&Number.isSafeInteger(observation.at_ms)&&observation.at_ms<=at&&range.min_ms>=boundary&&range.max_ms<=boundary+tolerance;
}
/** Caller supplies fully validated observations, including their immutable archive closure. */
export function pickCalendarObservations(observations,period,at=Date.now()){
 const first=boundary=>observations.filter(o=>boundaryObservationEligible(o,boundary,{at})).sort((a,b)=>observationReadingBounds(a).max_ms-observationReadingBounds(b).max_ms||a.at_ms-b.at_ms||a.id.localeCompare(b.id))[0]||null;
 const start=first(period.start_ms),end=period.future?null:period.ongoing?observations.filter(o=>{const range=observationReadingBounds(o);return range&&range.min_ms>=period.start_ms&&range.max_ms<period.end_ms&&o.at_ms<=at;}).sort((a,b)=>observationReadingBounds(b).max_ms-observationReadingBounds(a).max_ms||b.at_ms-a.at_ms)[0]||null:first(period.end_ms);
 const range=end&&observationReadingBounds(end),reasons=[];
 if(period.future)reasons.push('所选日历周期尚未开始');
 if(!start)reasons.push('缺少美东起始零点后10分钟内的完整观测');
 if(!end)reasons.push(period.ongoing?'本周期尚无有效最新观测':'缺少美东结束零点后10分钟内的完整观测');
 if(start&&end&&start.id===end.id)reasons.push('需要两个独立观测时点');
 return {start,end,reasons,latest_age_seconds:range?Math.max(0,(at-range.max_ms)/1000):null,needs_update:!!period.ongoing&&!!range&&at-range.max_ms>BOUNDARY_TOLERANCE_MS};
}
export function calendarGrowth(row,baseline,start,end,period,at=Date.now()){
 const missing=reason=>({value:null,reason,baseline_at:null,policy:CALENDAR_POLICY});
 if(!start||!boundaryObservationEligible(start,period.start_ms,{at}))return missing('缺少美东起始零点后10分钟内的完整观测');
 if(!end)return missing(period.ongoing?'本周期尚无有效最新观测':'缺少美东结束零点后10分钟内的完整观测');
 if(!period.ongoing&&!boundaryObservationEligible(end,period.end_ms,{at}))return missing('缺少美东结束零点后10分钟内的完整观测');
 if(!baseline||baseline.id!==row.id||baseline.platform!==row.platform||baseline.work_id!==row.work_id||baseline.language!==row.language||baseline.rank_eligible===false)return missing('起始观测没有同身份作品，不填作零增长');
 for(const counter of [row.counter,baseline.counter])if(!counter||counter.comparison_eligible===false||counter.growth_supported===false||counter.precision!=='public_integer'||!Number.isSafeInteger(counter.value)||counter.value<0)return missing('公开计数缺失、约值或等待核对，不能比较日历增长');
 if(row.counter.field!==baseline.counter.field||row.counter.semantic_version!==baseline.counter.semantic_version||row.counter.comparison_scope_hash!==baseline.counter.comparison_scope_hash)return missing('公开计数口径、成员或媒体版本变化，不跨版本比较');
 const baselineAt=Date.parse(start.row_times?.[row.id]),endAt=Date.parse(end.row_times?.[row.id]),range=observationReadingBounds(end);
 if(!Number.isFinite(baselineAt)||!Number.isFinite(endAt)||start.id===end.id||endAt<=baselineAt)return missing('需要两个独立且顺序有效的观测时点');
 if(period.ongoing&&(!range||range.min_ms<period.start_ms||range.max_ms>=period.end_ms||end.at_ms>at))return missing('最新观测不在所选日历周期内');
 if(row.counter.value<baseline.counter.value)return missing('来源计数回退，等待核对');
 if(start.read_components?.[row.id]||end.read_components?.[row.id]){
  const a=start.read_components?.[row.id],b=end.read_components?.[row.id],map=new Map(a?.map(c=>[c.publication_id,c]));
  if(!a?.length||!b?.length||map.size!==a.length||a.length!==b.length||new Set(b.map(c=>c.publication_id)).size!==b.length||b.some(c=>!map.has(c.publication_id)||map.get(c.publication_id).field!==c.field))return missing('组成剧集或计数字段变化，不跨集合比较');
  if(b.some(c=>!Number.isSafeInteger(c.value)||!Number.isSafeInteger(map.get(c.publication_id).value)||c.value<map.get(c.publication_id).value))return missing('组成剧集计数回退，等待核对');
 }
 return {value:row.counter.value-baseline.counter.value,reason:null,policy:CALENDAR_POLICY,scope:'日历边界采样增长',baseline_at:new Date(baselineAt).toISOString(),endpoint_at:new Date(endAt).toISOString(),baseline_observation_id:start.id,endpoint_observation_id:end.id,baseline_snapshot_id:start.snapshot_id,endpoint_snapshot_id:end.snapshot_id,baseline_value:baseline.counter.value,window_hours:(endAt-baselineAt)/3600000,start_offset_seconds:(baselineAt-period.start_ms)/1000,end_offset_seconds:period.ongoing?null:(endAt-period.end_ms)/1000,official_statistics_updated_at:null};
}

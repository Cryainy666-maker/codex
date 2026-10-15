import {CALENDAR_TIMEZONE,calendarDate,shiftCalendarDate,calendarMidnight,weekMonday,calendarWeek,calendarPeriod} from './calendar-period.mjs';
export const RETENTION_POLICY='last-30-ny-calendar-days-v1';
export const RETENTION_DAYS=30;
/** Query scope only. This function neither generates historical measurements nor deletes data. */
export function retentionWindow(at=Date.now()){
 if(!Number.isSafeInteger(at))throw new Error('保留窗口时点无效');
 const to_date=calendarDate(at),from_date=shiftCalendarDate(to_date,-(RETENTION_DAYS-1)),until_date=shiftCalendarDate(to_date,1),from_ms=calendarMidnight(from_date),until_ms=calendarMidnight(until_date),monday=weekMonday(from_date),first_full_week_date=monday===from_date?monday:shiftCalendarDate(monday,7);
 return {policy:RETENTION_POLICY,timezone:CALENDAR_TIMEZONE,days:RETENTION_DAYS,from_date,to_date,until_date,from_ms,until_ms,from_at:new Date(from_ms).toISOString(),until_at:new Date(until_ms).toISOString(),first_full_week_date,min_week:calendarWeek(first_full_week_date),max_week:calendarWeek(to_date),label:'最近30个美东自然日（含今天）'};
}
/** Retention eligibility is separate from actual start/end measurement availability. */
export function retentionSelection({kind='day',date,week,at=Date.now()}={}){
 const window=retentionWindow(at),period=calendarPeriod({kind,date,week,at});let state='available',reason=null;
 if(period.future){state='future';reason='所选日期或周尚未开始';}
 else if(period.end_ms<=window.from_ms){state='expired';reason='所选日期或周超出最近30个美东自然日的查询范围';}
 else if(period.start_ms<window.from_ms){state='retention_partial';reason='所选周跨越保留起点，只剩部分日期，不能计算完整周榜';}
 return {window,period,state,full_period_retained:state==='available',rank_allowed:state==='available',history_lookup_allowed:state==='available'||state==='retention_partial',reason_codes:state==='available'?[]:[state],reasons:reason?[reason]:[]};
}

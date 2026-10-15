import {calendarDate,weekMonday,shiftCalendarDate,CALENDAR_TIMEZONE} from './calendar-period.mjs';
export const sortName=sort=>({day:'日历日',week:'日历周',cumulative:'累计', '1h':'滚动一小时','24h':'滚动24小时','168h':'滚动7天'}[sort]||sort);
export const newYorkTime=value=>{
 if(!value)return '尚无观测';
 const at=new Date(value);if(!Number.isFinite(at.getTime()))return '时间未知';
 const p=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:CALENDAR_TIMEZONE,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23',timeZoneName:'shortOffset'}).formatToParts(at).filter(p=>p.type!=='literal').map(p=>[p.type,p.value]));
 return p.year+'-'+p.month+'-'+p.day+' '+p.hour+':'+p.minute+':'+p.second+' ('+p.timeZoneName+')';
};
export const calendarDefaults=at=>{const date=calendarDate(at);return {date,weekStart:weekMonday(date)};};
export function calendarMonthRange(date){const from=date.slice(0,8)+'01',next=shiftCalendarDate(from,32).slice(0,8)+'01';return {from,to:shiftCalendarDate(next,-1)};}
export const boardSelectionKey=({platform,sort,query='',observation='',content='all',date='',weekStart='',timezone=CALENDAR_TIMEZONE})=>JSON.stringify([platform,sort,query,sort==="day"||sort==="week"?"":observation,content,sort==='day'?date:'',sort==='week'?weekStart:'',timezone]);
export function boardQuery({platform,sort,query='',observation='',content='all',date='',weekStart='',timezone=CALENDAR_TIMEZONE}){
 const parameters=new URLSearchParams({platform,sort,content,search:query,limit:'20'});
 if(sort==='day'||sort==='week'){parameters.set('timezone',timezone);if(sort==='day'&&date)parameters.set('date',date);if(sort==='week'&&weekStart)parameters.set('week_start',weekStart);}
 else if(observation)parameters.set('observation',observation);
 return parameters;
}
export const activeBoardGrowth=(row,sort)=>sort==='day'||sort==='week'?row.period_growth||{value:null,reason:'暂无日历端点',baseline_at:null}:sort==='1h'?row.growth_1h:sort==='168h'?row.growth_168h:row.growth_24h;
export function createOwnedCsv(board,{sort=board.sort,platform=board.platform,content=board.content_filter||'all'}={}){
 const cell=v=>'"'+(/^[=+@\-\t\r]/.test(String(v??''))?"'"+String(v??''):String(v??'')).replaceAll('"','""')+'"',calendar=board.calendar;
 const headers=['排名','中文参考译名','原名','语言','集数','公开计数字段','所选观测累计','排名口径','排序增量','开始实际读数时间','结束实际读数时间','实际间隔小时','开始观测ID','结束观测ID','开始快照ID','结束快照ID','开始计数','作品ID','官方入口','入口类型','政策版本','IANA时区','日历日期','周一起始日','目标开始UTC','目标结束UTC','开始偏差秒','结束偏差秒','周期状态','结束观测陈旧秒','官方精确日历统计','当前分类','分类核验时间','分类证据链接','官网计数显示原文','来源计数语义','制作方式','人物形态','正片画幅','叙事类型','缺测原因','缺失边界'];
 const values=(board.rows||[]).map(row=>{const g=activeBoardGrowth(row,sort);return [row.rank,row.title_zh,row.original_title,row.language,row.episodes,row.counter.field,row.counter.precision==='public_integer'?row.counter.value:row.counter.raw_display,sortName(sort),sort==='cumulative'?null:g.value,sort==='cumulative'?null:g.baseline_at,g.endpoint_at||row.source_read_at,g.window_hours,g.baseline_observation_id,g.endpoint_observation_id||board.observation_id,g.baseline_snapshot_id,g.endpoint_snapshot_id||board.snapshot_id,g.baseline_value,row.id,row.entry?.status==='verified'?row.entry.url:'',row.entry?.kind,calendar?.policy||'rolling-public-field-v1',calendar?.timezone||CALENDAR_TIMEZONE,calendar?.kind==='day'?calendar.date:'',calendar?.kind==='week'?calendar.date:'',calendar?.start_at,calendar?.end_at,g.start_offset_seconds,g.end_offset_seconds,calendar?.state,calendar?.latest_age_seconds,calendar?false:'',row.classification?.label,row.classification?.verified_at,row.classification?.evidence?.map(e=>e.source_url).join(' | '),row.counter.raw_display,row.counter.semantic_version,row.classification?.production_label,row.classification?.visual_label,row.classification?.orientation_label,row.classification?.narrative_label,sort==='cumulative'?'':g.reason||calendar?.reasons?.join('；')||'',calendar?.missing_boundaries?.join('|')];});
 const label=calendar?.date||(board.observed_at?calendarDate(Date.parse(board.observed_at)):'无观测');
 return {csv:'\ufeff'+[headers,...values].map(row=>row.map(cell).join(',')).join('\r\n'),filename:['DramaPulse',platform,content,sort,label,'America-New_York'].join('_')+'.csv'};
}


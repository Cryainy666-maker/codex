export const SOURCES = [
 {id:'sceneweaver',name:'SceneWeaver',url:'https://www.sceneweaver.ai/originals',hosts:['www.sceneweaver.ai'],color:'#8b5cf6',enabled:true,schedule_enabled:true,schedule_interval_seconds:600,request_budgeted:true,growth_supported:true,ai_focus:true,metric_label:'声明剧集公开计数之和',scope_label:'官方Originals本页完整声明集合；非全站全集'},
 {id:'reelshort',name:'ReelShort',url:'https://www.reelshort.com/',hosts:['www.reelshort.com','reelshort.com'],color:'#fc225c',enabled:true,growth_supported:true,metric_label:'公开累计字段',scope_label:'TOP书架公开JSON；首页额外作品仅发现'},
 {id:'dramabox',name:'DramaBox',url:'https://www.dramabox.com/browse/0',hosts:['www.dramabox.com','dramabox.com'],color:'#0669ef',enabled:true,growth_supported:true,durable_catalog:true,schedule_interval_seconds:3600,metric_label:'官网原始计数字段',scope_label:'实际公开目录连续发现、逐作品字段；全范围核验中'},
 {id:'goodshort',name:'GoodShort',url:'https://www.goodshort.com/dramas/playlets',hosts:['www.goodshort.com','goodshort.com'],color:'#08b475',enabled:true,growth_supported:true,durable_catalog:true,public_api_catalog:true,source_channel:'goodshort-genres-search-v1',schedule_interval_seconds:600,metric_label:'官网公开整数（英语查询）',scope_label:'官网英语列表，独立分页采集；全部语种覆盖待核'},
 {id:'netshort',name:'NetShort',url:'https://netshort.com/hotseries',hosts:['netshort.com','www.netshort.com'],color:'#00b699',enabled:true,metric_label:'官方热门目录顺序',scope_label:'官网热门专区第一页'},
 {id:'shortmax',name:'ShortMax',url:'https://www.shorttv.live/',hosts:['www.shorttv.live','shorttv.live'],color:'#f05a17',enabled:true,growth_supported:true,metric_label:'官网公开播放字段',scope_label:'本次官网首页公开候选及作品页'},
 {id:'dramawave',name:'DramaWave',url:'https://mydramawave.com/',hosts:['mydramawave.com','www.mydramawave.com'],color:'#09a9de',enabled:false,reason:'已找到官方活动页8条公开简介，但非普通榜单目录；尚无20部剧身份、入口与可验证统计口径'},
 {id:'freereels',name:'FreeReels',url:'https://free-reels.com/',hosts:['free-reels.com','www.free-reels.com'],color:'#ef9200',enabled:false,reason:'已核实官方域名及应用主体，页面仍为动态壳；尚无20部剧ID、真实入口与可验证收藏字段'},
 {id:'tiktok',name:'TikTok',url:'https://www.tiktok.com/',hosts:['www.tiktok.com','tiktok.com'],color:'#7e36e9',enabled:false,reason:'未取得官方全平台短剧Top20数据源；授权账号视频接口不能替代全平台榜单'}
];
export const sourceById=id=>SOURCES.find(s=>s.id===id);
export const entryVersion=platform=>platform==='sceneweaver'?'official-sceneweaver-entry-v11':platform==='reelshort'?'official-entry-v2':'official-entry-v5';

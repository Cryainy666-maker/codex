export const SOURCES = [
 {id:'reelshort',name:'ReelShort',url:'https://www.reelshort.com/',hosts:['www.reelshort.com','reelshort.com'],color:'#fc225c',enabled:true,metric_label:'公开累计字段',scope_label:'官网公开书架'},
 {id:'dramabox',name:'DramaBox',url:'https://www.dramabox.com/browse/0',hosts:['www.dramabox.com','dramabox.com'],color:'#0669ef',enabled:true,metric_label:'官网展示量（约）',scope_label:'官网书架及目录前2页'},
 {id:'goodshort',name:'GoodShort',url:'https://www.goodshort.com/dramas/playlets',hosts:['www.goodshort.com','goodshort.com'],color:'#08b475',enabled:true,metric_label:'官网展示量（约）',scope_label:'官网热门目录前2页'},
 {id:'netshort',name:'NetShort',url:'https://netshort.com/hotseries',hosts:['netshort.com','www.netshort.com'],color:'#00b699',enabled:true,metric_label:'官方热门目录顺序',scope_label:'官网热门专区第一页'},
 {id:'shortmax',name:'ShortMax',url:'https://www.shorttv.live/',hosts:['www.shorttv.live','shorttv.live'],color:'#f05a17',enabled:true,metric_label:'官网公开播放字段',scope_label:'本次官网首页公开候选及作品页'},
 {id:'dramawave',name:'DramaWave',url:'https://mydramawave.com/',hosts:['mydramawave.com','www.mydramawave.com'],color:'#09a9de',enabled:false,reason:'官方动态目录尚未取得可核验的20条作品；不使用同名非官方站代替'},
 {id:'freereels',name:'FreeReels',url:'https://free-reels.com/',hosts:['free-reels.com','www.free-reels.com'],color:'#ef9200',enabled:false,reason:'官方动态目录仍待接入；未取得完整作品ID与公开收藏口径'},
 {id:'tiktok',name:'TikTok',url:'https://www.tiktok.com/',hosts:['www.tiktok.com','tiktok.com'],color:'#7e36e9',enabled:false,reason:'未取得官方全平台短剧Top20数据源；授权账号视频接口不能替代全平台榜单'}
];
export const sourceById=id=>SOURCES.find(s=>s.id===id);
export const entryVersion=platform=>platform==='reelshort'?'official-entry-v2':'official-entry-v5';

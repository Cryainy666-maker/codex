// Decode only JSON shipped inside public HTML. Never execute website scripts.
export const text=value=>String(value??'').replace(/&#(?:x([a-f0-9]+)|(\d+));/gi,(_,hex,num)=>String.fromCodePoint(parseInt(hex||num,hex?16:10))).replaceAll('&amp;','&').replaceAll('&quot;','"').replaceAll('&apos;',"'").replaceAll('&#39;',"'").replace(/<[^>]*>/g,'').replace(/\s+/g,' ').trim();
export const safeInteger=value=>Number.isSafeInteger(value)&&value>=0?value:null;
export function jsonAt(source,start=0){
 let quoted=false,escape=false,depth=0,end=-1;
 for(let i=start;i<source.length;i++){const c=source[i];if(quoted){if(escape)escape=false;else if(c==='\\')escape=true;else if(c==='"')quoted=false;}else if(c==='"')quoted=true;else if(c==='{'||c==='[')depth++;else if(c==='}'||c===']'){if(--depth===0){end=i+1;break;}}}
 if(end<0)throw new Error('官网公开JSON不完整');
 try{return JSON.parse(source.slice(start,end));}catch{throw new Error('官网公开JSON格式改变');}
}
export function initialState(html){const marker='window.__INITIAL_STATE__=',i=html.indexOf(marker);if(i<0)throw new Error('官网公开状态缺失');return jsonAt(html,i+marker.length);}
export function flightData(html){
 const parts=[];for(const match of html.matchAll(/<script[^>]*>self\.__next_f\.push\((\[[\s\S]*?\])\)\s*;?<\/script>/g)){let a;try{a=JSON.parse(match[1]);}catch{throw new Error('官网目录片段不完整');}if(a[0]===1&&typeof a[1]==='string')parts.push(a[1]);}
 const rows=[];for(const line of parts.join('').split('\n')){const colon=line.indexOf(':');if(colon<0||!/^[[{]/.test(line.slice(colon+1)))continue;try{rows.push(JSON.parse(line.slice(colon+1)));}catch{throw new Error('官网目录片段格式改变');}}
 if(!rows.length)throw new Error('官网公开目录数据缺失');return rows;
}
export function findObjects(value,predicate,out=[]){if(!value||typeof value!=='object')return out;if(predicate(value))out.push(value);for(const v of Object.values(value))if(v&&typeof v==='object')findObjects(v,predicate,out);return out;}
export function hrefs(html){return [...new Set([...html.matchAll(/\bhref=["']([^"']+)["']/gi)].map(m=>text(m[1])))];}
export function displayedCounter(value){
 const raw=text(value),m=raw.replaceAll(',','').match(/^(\d+(?:\.\d+)?)\s*(K|M|B|万|亿)?$/i);if(!m)return null;
 const unit=m[2]?.toUpperCase(),multiplier={K:1e3,M:1e6,B:1e9,'万':1e4,'亿':1e8}[unit]||1,n=Number(m[1])*multiplier;
 if(!Number.isFinite(n)||n<0||n>Number.MAX_SAFE_INTEGER)return null;
 const decimals=(m[1].split('.')[1]||'').length;
 return {value:n,raw_display:raw,precision:'display_rounded',display_step:multiplier/10**decimals,growth_supported:false};
}

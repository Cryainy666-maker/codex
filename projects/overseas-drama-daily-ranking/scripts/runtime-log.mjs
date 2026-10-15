import fs from 'node:fs';
import path from 'node:path';
let activeLogger=null;
export function setRuntimeLogger(logger){activeLogger=logger;}
export function getRuntimeLogger(){return activeLogger;}
export function createRuntimeLogger(directory,{maxBytes=1024*1024,maxFiles=3,deferred=false}={}){
 if(!Number.isSafeInteger(maxBytes)||maxBytes<512||maxBytes>16*1024*1024||!Number.isSafeInteger(maxFiles)||maxFiles<1||maxFiles>10)throw new Error('Invalid bounded log settings');
 const file=path.join(directory,'runtime.log'),secrets=new Set(),pending=[];const bufferLimit=Math.min(maxBytes,65536);let active=false,pendingBytes=0,dropped=0,failures=0,last_error=null;
 const failed=error=>{failures++;last_error=typeof error?.code==='string'?error.code:'LOG_WRITE_FAILED';return false;};
 const clean=(value,key='',depth=0)=>{
  if(/secret|token|nonce|authorization|cookie|password/i.test(key))return '[REDACTED]';
  if(depth>5)return '[DEPTH_LIMIT]';if(value===null||value===undefined||typeof value==='boolean'||typeof value==='number')return value;
  if(typeof value==='string'){let text=value;for(const secret of secrets)text=text.split(secret).join('[REDACTED]');return text.length>512?text.slice(0,512)+'[TRUNCATED]':text;}
  if(Array.isArray(value))return value.slice(0,20).map(item=>clean(item,'',depth+1));
  if(typeof value==='object')return Object.fromEntries(Object.entries(value).slice(0,24).map(([name,item])=>[name,clean(item,name,depth+1)]));return String(value);
 };
 function append(text){
  if((fs.existsSync(file)?fs.statSync(file).size:0)+Buffer.byteLength(text)>maxBytes){
   for(let index=maxFiles-1;index>=1;index--){const from=index===1?file:file+'.'+(index-1),to=file+'.'+index;if(fs.existsSync(to))fs.unlinkSync(to);if(fs.existsSync(from))fs.renameSync(from,to);}
   if(maxFiles===1&&fs.existsSync(file))fs.unlinkSync(file);
  }
  fs.appendFileSync(file,text,{encoding:'utf8',mode:0o600});
 }
 function activate(){try{fs.mkdirSync(directory,{recursive:true});active=true;while(pending.length){const text=pending.shift();pendingBytes-=Buffer.byteLength(text);append(text);}return true;}catch(error){active=false;return failed(error);}}
 function write(level,event,detail={}){try{
  if(!['info','warn','error','debug'].includes(level))level='info';
  let text=JSON.stringify({at:new Date().toISOString(),level,event:clean(String(event)),detail:clean(detail)})+'\n';
  const limit=Math.min(8192,Math.floor(maxBytes/2));if(Buffer.byteLength(text)>limit)text=JSON.stringify({at:new Date().toISOString(),level,event:clean(String(event)).slice(0,80),truncated:true})+'\n';
  if(active)append(text);else{pending.push(text);pendingBytes+=Buffer.byteLength(text);while(pendingBytes>bufferLimit||pending.length>128){pendingBytes-=Buffer.byteLength(pending.shift());dropped++;}}return true;
 }catch(error){return failed(error);}
 }
 if(!deferred)activate();
 return {file,maxBytes,maxFiles,write,activate,deactivate(){active=false;},stats(){return {active,buffered_bytes:pendingBytes,buffered_lines:pending.length,dropped,failures,last_error};},registerSecret(value){if(typeof value==='string'&&value.length>=16)secrets.add(value);}};
}

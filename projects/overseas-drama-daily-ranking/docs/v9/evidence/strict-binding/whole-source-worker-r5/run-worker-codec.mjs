import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import http from 'node:http';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
const root=path.dirname(fileURLToPath(import.meta.url)),source=path.join(root,'..','..','source-review-r5-1'),hash=b=>createHash('sha256').update(b).digest('hex');
const manifestBytes=await fs.readFile(path.join(source,'SOURCE-MANIFEST.json'));assert.equal(hash(manifestBytes),'a3434d91bf9262b23bce9da54fee34be0b9c8b2c1a58bc7c57a8fe22a26d7da5');const manifest=JSON.parse(manifestBytes),modules=[];
await fs.mkdir(path.join(root,'frozen-component'),{recursive:true});await fs.mkdir(path.join(root,'runtime-temp'),{recursive:true});process.env.TEMP=path.join(root,'runtime-temp');process.env.TMP=process.env.TEMP;
for(const name of ['bounded-json.mjs','bounded-json-core.mjs']){const input='app/lib/'+name,bytes=await fs.readFile(path.join(source,input)),expected=manifest.files.find(file=>file.path===input);assert.equal(bytes.length,expected.bytes);assert.equal(hash(bytes),expected.sha256);await fs.writeFile(path.join(root,'frozen-component',name),bytes);modules.push({path:input,sha256:hash(bytes),bytes:bytes.length});}
const {Miniflare}=await import('file:///C:/example/workspace/%E5%BC%80%E5%8F%91/%E6%B5%B7%E5%A4%96%E7%9F%AD%E5%89%A7%E6%AF%8F%E6%97%A5%E6%A6%9C%E5%8D%95/website/node_modules/miniflare/dist/src/index.js');
const mf=new Miniflare({rootPath:root,modules:true,scriptPath:path.join(root,'worker-codec-check.mjs'),compatibilityDate:'2026-05-15',cachePersist:false,kvPersist:false});let response,failure;
try{
 const ready=new URL(String(await mf.ready));assert.equal(ready.hostname,'127.0.0.1');ready.pathname='/codec-check';console.log(JSON.stringify({starting:'Actual local Worker codec3000',loopback:ready.origin,modules}));
 response=await new Promise((resolve,reject)=>{const request=http.get(ready,res=>{let text='';res.setEncoding('utf8');res.on('data',part=>{text+=part;if(Buffer.byteLength(text)>1024*1024)request.destroy(Error('Unexpectedly large test response'));});res.on('end',()=>{try{resolve({status:res.statusCode,body:JSON.parse(text)});}catch(error){reject(error);}});});request.setTimeout(60000,()=>request.destroy(Error('Worker test timeout')));request.on('error',reject);});
 assert.equal(response.status,200);assert.equal(response.body.passed,true);
}catch(error){failure={message:error.message,stack:error.stack};process.exitCode=1;
}finally{
 await mf.dispose();const report={kind:'Independent local workerd Worker codec execution, not Node+D1 proxy',source_manifest_SHA256:hash(manifestBytes),copied_modules:modules,miniflare:'4.20260515.0',node_used_only_as_launcher:process.version,no_nodejs_compat_flag:true,actual_loopback_HTTP:true,response,failure,passed:!failure&&response?.body?.passed===true,no_D1_tests_repeated:true,source_network_requests:0,real_DB:false,cloud_resources:false,cloud_CPU_or_free_plan_not_verified:true,script_SHA256:hash(await fs.readFile(fileURLToPath(import.meta.url))),worker_SHA256:hash(await fs.readFile(path.join(root,'worker-codec-check.mjs')))};await fs.writeFile(path.join(root,'actual-worker-codec-r5.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report));
}

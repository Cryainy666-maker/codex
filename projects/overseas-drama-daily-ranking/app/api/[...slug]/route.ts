import { env, waitUntil } from "cloudflare:workers";
import { handleRankingRequest } from "../../lib/rankings.mjs";
import { handleOwnedRequest } from "../../lib/owned-engine.mjs";
import { handleManjuRequest } from "../../lib/manju-top5.mjs";
export const dynamic = "force-dynamic";
function options(request:Request){
  const runtime=env as unknown as Cloudflare.Env;
  return {background:(promise:Promise<unknown>)=>waitUntil(promise),budgetMs:24000,access:{ownerEmail:runtime.RANKING_OWNER_EMAIL,serviceTokenHash:runtime.RANKING_SERVICE_TOKEN_HASH,localPreview:import.meta.env.DEV===true&&['127.0.0.1','localhost'].includes(new URL(request.url).hostname)}};
}
export async function GET(request:Request){
 const path=new URL(request.url).pathname;
 if(path.startsWith('/api/manju/'))return handleManjuRequest(request,env.DB,options(request));
 if(path.startsWith('/api/owned/'))return handleOwnedRequest(request,env.DB,options(request));
 if(path==='/api/update')return new Response(JSON.stringify({retired:true,new_contract:'/api/owned/contract',detail:'旧第三方更新已停用'}),{status:410,headers:{'Content-Type':'application/json'}});
 const response=await handleRankingRequest(request,env.DB,options(request));
 if(path==='/api/boards'&&response.ok){const data=await response.json() as Record<string,unknown>;return Response.json({...data,can_update:false,plan:{status:'retired',time:null},source_update_time:'历史参考'});}
 return response;
}
export async function POST(request:Request){
 if(new URL(request.url).pathname.startsWith('/api/manju/'))return handleManjuRequest(request,env.DB,options(request));
 if(new URL(request.url).pathname.startsWith('/api/owned/'))return handleOwnedRequest(request,env.DB,options(request));
 return Response.json({retired:true,detail:'历史参考档案只读；请使用独立采集入口'}, {status:410});
}

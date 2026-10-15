// Offline transport fixture: this module never calls a network API.
import {GOODSHORT_API} from '../../app/lib/goodshort-api-schema.mjs';
export function syntheticGoodshortApi({count=24,at=Date.parse('2026-10-15T02:00:00Z'),value=100,apiLatency=20}={}){
 const calls=[],books=Array.from({length:count},(_,i)=>({bookId:String(31000010000+i),bookName:'Offline API Story '+i,language:'ENGLISH',viewCount:value,viewCountDisplay:String(value),followCount:0,chapterCount:40,bookResourceUrl:'offline-api-story-'+(31000010000+i),introduction:'A mother returns to protect her child and expose a betrayal.',tagsList:[{name:'Family'}]}));
 const work=b=>'https://www.goodshort.com/drama/'+b.bookResourceUrl;
 const episode=b=>'https://www.goodshort.com/episode/'+b.bookResourceUrl+'/001-'+(90000000+books.indexOf(b));
 const html=(data,heading,link='')=>'<h1>'+heading+'</h1>'+(link?'<a href="'+link+'">Episode1</a>':'')+'<script>window.__INITIAL_STATE__='+JSON.stringify(data)+'</script>';
 return {calls,books,clock:()=>at,setAt:t=>{at=t;},setValue:v=>{for(const b of books){b.viewCount=v;b.viewCountDisplay=String(v);}},setApiLatency:v=>{apiLatency=v;},work,episode,
  fetcher:async(input,options={})=>{
   const url=String(input),call={url,method:options.method||'GET',at};calls.push(call);
   if(url===GOODSHORT_API.url){const payload=JSON.parse(options.body);call.payload=payload;at+=apiLatency;const p=payload.pageNo;return new Response(JSON.stringify({status:0,success:true,data:{books:{current:p,size:12,total:books.length,pages:Math.ceil(books.length/12),records:books.slice((p-1)*12,p*12)}}}),{headers:{'Content-Type':'application/json',Date:new Date(at).toUTCString()}});}
   at+=20;const book=books.find(b=>work(b)===url||episode(b)===url);if(!book)throw new Error('Unexpected offline request: '+url);
   const chapter=String(90000000+books.indexOf(book)),body=url===work(book)?html({BookInfoModule:{book,firstChapterVo:{id:chapter,bookId:book.bookId,prevChapterId:0,chapterName:'001',index:0,chapterResourceUrl:'001-'+chapter}}},book.bookName,episode(book)):html({BookRead:{bookInfo:book,chapterInfo:{id:chapter,bookId:book.bookId,chapterName:'001'}}},book.bookName+' Episode 1');
   return new Response(body,{headers:{'Content-Type':'text/html',Date:new Date(at).toUTCString()}});
  }
 };
}

// An offline source fixture. The fetcher below never calls fetch or a network API.
import {sourceById} from '../../app/lib/source-registry.mjs';

export function createSyntheticSource({platform='dramabox',count=3000,at=Date.parse('2026-10-15T06:00:00Z'),requestMs=100}={}) {
  const pages=Math.ceil(count/12),calls=[],source=sourceById(platform);
  const books=Array.from({length:count},(_,i)=>({
    bookId:String((platform==='goodshort'?31000010000:42000010000)+i),
    bookName:'Synthetic Story '+String(i).padStart(4,'0'),language:'ENGLISH',
    chapterCount:40,viewCount:1000+i,followCount:20,viewCountDisplay:'6.6M',
    introduction:'A mother returns to confront betrayal.',chapter:i+6000,
  }));
  const workUrl=b=>platform==='goodshort'?'https://www.goodshort.com/drama/test-story-'+b.bookId:'https://www.dramabox.com/drama/'+b.bookId+'/test-story';
  const episode=b=>platform==='goodshort'?'https://www.goodshort.com/episode/test-story-'+b.bookId+'/001-'+b.chapter:'https://www.dramabox.com/video/'+b.bookId+'_test-story/'+b.chapter+'_Episode-1';
  const pageUrl=n=>n===1?source.url:platform==='goodshort'?source.url+'?page='+n:source.url+'/'+n;
  function html(data,anchors=[],heading='') {
    return '<h1>'+heading+'</h1>'+anchors.map(u=>'<a href="'+u+'">entry</a>').join('')+
      (platform==='goodshort'?'<script>window.__INITIAL_STATE__='+JSON.stringify(data)+'</script>':'<script id="__NEXT_DATA__">'+JSON.stringify({props:{pageProps:data}})+'</script>');
  }
  function content(url) {
    const p=new URL(url),page=platform==='goodshort'?Number(p.searchParams.get('page')||1):Number(p.pathname.match(/\/browse\/0\/(\d+)/)?.[1]||1);
    if(p.pathname.includes('/browse/')||p.pathname==='/dramas/playlets') {
      const batch=books.slice((page-1)*12,page*12),data={bookList:batch,pageNo:page,pages,locale:'en',typeTwoId:0,total:books.length,totalPage:pages,popular:'ALL'};
      return html(platform==='goodshort'?{Browse:data}:data,[...batch.map(workUrl),...(page<pages?[pageUrl(page+1)]:[])]);
    }
    const b=books.find(b=>url===workUrl(b)||url===episode(b));
    if(!b)throw new Error('Unexpected offline fixture URL: '+url);
    if(url===episode(b))return html(platform==='goodshort'?{BookRead:{bookInfo:b,chapterInfo:{id:b.chapter,bookId:b.bookId,chapterName:'001'}}}:{bookInfo:b},[],b.bookName+' Episode 1');
    const data=platform==='goodshort'?{BookInfoModule:{book:b,firstChapterVo:{bookId:b.bookId,prevChapterId:0,chapterName:'001',index:0,id:b.chapter}}}:{bookInfo:b,chapterList:[{index:0,indexStr:'001',id:String(b.chapter)}]};
    return html(data,[episode(b)],b.bookName);
  }
  return {
    platform,books,calls,workUrl,episode,pageUrl,content,synthetic:true,network_requests:0,
    clock:()=>at,setAt:value=>{at=value;},
    fetcher:async url=>{calls.push({url,at});at+=requestMs;return new Response(content(url),{headers:{'Content-Type':'text/html',Date:new Date(at).toUTCString()}});},
    sleeper:async ms=>{at+=ms;},
  };
}

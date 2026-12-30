/* 離線快取：首頁、字型、圖示和全部朗讀音檔。
   版本號由 index.html 的 APP 帶進來（sw.js?v=v1.6），網站改版就換一份新快取、清掉舊的。 */
const PREFIX='mochi-idiom-',CACHE=PREFIX+(new URL(location.href).searchParams.get('v')||'dev');
const CORE=['kai.woff2','icon.png'];

self.addEventListener('install',e=>e.waitUntil((async()=>{
  const get=async u=>{const r=await fetch(u,{cache:'reload'});if(!r.ok)throw new Error(u+' '+r.status);return r};
  // 音檔清單直接從首頁的題庫取，不另外維護一份
  const page=await get('./'),html=await page.clone().text();
  const words=[...html.matchAll(/^\[\d+, "([^"]+)"/gm)].map(m=>m[1]);
  const c=await caches.open(CACHE);
  await c.put('./',page);
  await Promise.all([...CORE,...words.map(w=>'audio/'+encodeURIComponent(w)+'.mp3')].map(async u=>c.put(u,await get(u))));
  await self.skipWaiting();
})()));

self.addEventListener('activate',e=>e.waitUntil((async()=>{
  // 同一個網域還有別的網站，只清自己的舊快取
  for(const k of await caches.keys())if(k.startsWith(PREFIX)&&k!==CACHE)await caches.delete(k);
  await self.clients.claim();
})()));

/* 首頁先走網路，才拿得到新版；沒網路或等超過 3 秒就用快取 */
async function page(req){
  const saved=await (await caches.open(CACHE)).match('./');
  const net=fetch(req);
  if(!saved)return net;
  const late=new Promise(ok=>setTimeout(ok,3000,saved));
  return Promise.race([net.then(r=>r.ok?r:saved,()=>saved),late]);
}
/* iPhone 播音檔會用 Range 分段要，快取裡是整個檔案，要自己切成 206 */
async function part(res,range){
  const m=/^bytes=(\d*)-(\d*)$/.exec(range);if(!m||!(m[1]||m[2]))return res;
  const buf=await res.arrayBuffer(),n=buf.byteLength;
  const from=m[1]?+m[1]:Math.max(0,n-m[2]),to=m[1]&&m[2]?Math.min(+m[2],n-1):n-1;
  if(from>to)return new Response(null,{status:416,headers:{'Content-Range':`bytes */${n}`}});
  return new Response(buf.slice(from,to+1),{status:206,headers:{'Content-Type':res.headers.get('Content-Type')||'audio/mpeg','Content-Length':String(to-from+1),'Content-Range':`bytes ${from}-${to}/${n}`,'Accept-Ranges':'bytes'}});
}
async function file(req){
  const hit=await (await caches.open(CACHE)).match(req.url,{ignoreSearch:true});
  if(!hit)return fetch(req);
  const range=req.headers.get('range');
  return range?part(hit,range):hit;
}
self.addEventListener('fetch',e=>{
  const r=e.request;
  if(r.method!=='GET'||!r.url.startsWith(self.registration.scope))return;
  e.respondWith(r.mode==='navigate'?page(r):file(r));
});

// Sunlight V83. Keep other applications and other scopes on this origin untouched.
const base=self.registration.scope;
const group='sunlight-builder@'+base+'#';
const cacheName=group+'83';
const absolute=p=>new URL(p,base).href;
const index=absolute('index.html');
const staticFiles=['manifest.webmanifest','icon-192.png','icon-512.png'].map(absolute);
self.addEventListener('install',event=>event.waitUntil((async()=>{
 const c=await caches.open(cacheName);
 await c.addAll([index,...staticFiles].map(p=>new Request(p,{cache:'reload'})));
 await self.skipWaiting();
})()));
self.addEventListener('activate',event=>event.waitUntil((async()=>{
 for(const key of await caches.keys())if(key.startsWith(group)&&key!==cacheName)await caches.delete(key);
 await self.clients.claim();
})()));
self.addEventListener('message',event=>{if(event.data?.type==='SKIP_WAITING')self.skipWaiting()});
self.addEventListener('fetch',event=>{
 const req=event.request;if(req.method!=='GET'||!req.url.startsWith(base))return;
 const u=new URL(req.url);u.search='';u.hash='';
 if(u.href===absolute('version.json')){event.respondWith(fetch(req,{cache:'no-store'}));return}
 const home=u.href===base||u.href===index;
 if(!home&&!staticFiles.includes(u.href))return;
 event.respondWith((async()=>{
  const c=await caches.open(cacheName),k=home?index:u.href;
  try{
   const r=await fetch(req,{cache:'no-cache'});
   if(r.ok&&(!home||r.headers.get('content-type')?.includes('text/html'))){
    try{await c.put(k,r.clone())}catch{}
   }
   if(!r.ok)return (await c.match(k))||r;
   return r
  }catch{return (await c.match(k))||Response.error()}
 })());
});

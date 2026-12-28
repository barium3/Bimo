// Only the standalone demo registers this worker. Model bytes are verified by the SDK.
const prefix='bimo-demo/', name=prefix+'__BIMO_BUILD__', files=__BIMO_FILES__
self.addEventListener('install',event=>event.waitUntil((async()=>{
  const cache=await caches.open(name)
  await cache.addAll(files)
  await self.skipWaiting()
})()))
self.addEventListener('activate',event=>event.waitUntil((async()=>{
  for(const k of await caches.keys())if(k.startsWith(prefix)&&k!==name)await caches.delete(k)
  await self.clients.claim()
})()))
self.addEventListener('fetch',event=>{
  const req=event.request,url=new URL(req.url)
  if(req.method!=='GET'||url.origin!==self.location.origin||!files.includes(url.pathname))return
  event.respondWith((async()=>{
    const cache=await caches.open(name)
    return await cache.match(url.pathname)||fetch(req)
  })())
})

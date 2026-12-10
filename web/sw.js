/* Cache only the static application, never transcripts, audio or requests to other origins. */
const CACHE="syntax-relay-static-v3";
const FILES=["./","./index.html","./style.css","./app.mjs","./formatter.mjs","./natural.mjs","./audio.mjs","./capture.worklet.js","./whisper.worker.mjs","./manifest.webmanifest","./icon.svg"];
self.addEventListener("install",event=>event.waitUntil(caches.open(CACHE).then(cache=>cache.addAll(FILES)).then(()=>self.skipWaiting())));
self.addEventListener("activate",event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith("syntax-relay-static-")&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",event=>{
 const req=event.request,url=new URL(req.url);
 if(req.method!=="GET"||url.origin!==self.location.origin||url.search)return;
 const allowed=FILES.some(path=>new URL(path,self.registration.scope).pathname===url.pathname)||["transformers.min.js","ort-wasm-simd-threaded.jsep.mjs","ort-wasm-simd-threaded.jsep.wasm"].some(file=>new URL("./vendor/"+file,self.registration.scope).pathname===url.pathname);
 if(!allowed)return;
 event.respondWith(fetch(req).then(response=>{if(response.ok){const clone=response.clone();event.waitUntil(caches.open(CACHE).then(cache=>cache.put(req,clone)));}return response;}).catch(async()=>{const cached=await caches.match(req,{cacheName:CACHE});return cached||new Response("Offline application asset unavailable",{status:503});}));
});

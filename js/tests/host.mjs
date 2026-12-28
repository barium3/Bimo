// Test fixture for isolated Chrome profiles. Only the SDK, blank document and pinned assets are served.
import {createServer} from 'node:http'
import {createHash} from 'node:crypto'
import {readFileSync,readdirSync} from 'node:fs'
import {join,extname} from 'node:path'
import {FILES} from '../src/pins.mjs'

const [base,src,mode]=process.argv.slice(2)
const routes=new Map()
const types={'.mjs':'text/javascript','.wasm':'application/wasm','.json':'application/json'}
function add(url,body,type=types[extname(url)]||'application/octet-stream'){
  routes.set(url,{type,body})
}
add('/bench.html','<!doctype html><meta charset="utf-8"><link rel="icon" href="data:,">','text/html')
for(const name of readdirSync(src)){
  if(/\.(mjs|wasm)$/.test(name))add('/src/'+name,readFileSync(join(src,name)))
}
// Cache only the test document and modules. The SDK must persist all model bytes itself.
add('/offline.js',`
  const paths=${JSON.stringify([...routes.keys()])}
  self.oninstall=e=>e.waitUntil(caches.open('test').then(c=>c.addAll(paths)))
  self.onactivate=e=>e.waitUntil(self.clients.claim())
  self.onfetch=e=>{
    if(paths.includes(new URL(e.request.url).pathname))e.respondWith(caches.match(e.request))
  }
`,'text/javascript')
for(const [key,[size,hash]] of Object.entries(FILES)){
  const data=readFileSync(join(base,key))
  if(data.length!==size||createHash('sha256').update(data).digest('hex')!==hash)throw Error('Unexpected resource '+key)
  add('/assets/'+key,data)
}
const host='127.0.0.1'
const server=createServer((req,res)=>{
  function fail(code){res.writeHead(code);res.end()}
  if(req.headers.host!==host+':'+server.address().port)return fail(403)
  if(!['GET','HEAD'].includes(req.method))return fail(405)
  if(![undefined,'none','same-origin'].includes(req.headers['sec-fetch-site']))return fail(403)
  const file=routes.get(req.url.split('?')[0])
  if(!file)return fail(404)
  const headers={'Content-Type':file.type,'Content-Length':Buffer.byteLength(file.body),
    'Cache-Control':'no-store','Cross-Origin-Resource-Policy':'same-origin','X-Content-Type-Options':'nosniff',
    'Content-Security-Policy':"default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; img-src data:; frame-ancestors 'none'; base-uri 'none'"}
  if(mode!=='solo')Object.assign(headers,{'Cross-Origin-Embedder-Policy':'require-corp','Cross-Origin-Opener-Policy':'same-origin'})
  res.writeHead(200,headers)
  res.end(req.method==='HEAD'?undefined:file.body)
})
server.listen(0,host,()=>console.log('http://'+host+':'+server.address().port+'/'))

#!/usr/bin/env node
// Local examples only. No uploads, directory browsing, inference endpoints or remote access.
import {createServer} from 'node:http'
import {createHash} from 'node:crypto'
import {readFileSync,createReadStream,statSync,readdirSync} from 'node:fs'
import {join,extname,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {spawn} from 'node:child_process'
import {PACK_HASH,HEADER,SIZE} from '../src/packed.mjs'
import {openSync,readSync,closeSync} from 'node:fs'
import {FILES,REVISION} from '../src/pins.mjs'
const dir=fileURLToPath(new URL('..',import.meta.url))
const args=process.argv.slice(2)
if(args.includes('--help')){
  console.log('bimo-serve --assets /path/to/bimo [--port 53553] [--open] [--solo] [--index /path/to/default.bimo]')
  process.exit(0)
}
const read=k=>args.includes(k)?args[args.indexOf(k)+1]:undefined
const base=resolve(read('--assets')||process.env.BIMO_HOME||'assets')
const port=Number(read('--port')??53553)
if(!Number.isInteger(port)||port<0||port>65535)throw Error('无效端口')
const files=new Map(),types={'.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.html':'text/html; charset=utf-8','.json':'application/json','.wasm':'application/wasm','.txt':'text/plain; charset=utf-8'}
const digest=createHash('sha256').update(REVISION)
function add(route,source){
  const p=join(dir,source)
  files.set(route,p)
  digest.update(route).update(readFileSync(p))
}
for(const name of readdirSync(join(dir,'src')).sort())if(/\.(mjs|wasm)$/.test(name))add('/src/'+name,'src/'+name)
for(const name of ['index.html','bench.html','p5.min.js','sketch.mjs','ui.css','p5-license.txt'])add('/'+name,'examples/studio/'+name)
add('/','examples/studio/index.html')
add('/minimal/','examples/minimal/index.html')
add('/minimal/sketch.mjs','examples/minimal/sketch.mjs')
const shell=Array.from(files.keys())
const swTemplate=readFileSync(join(dir,'bin/app-worker.js'),'utf8')
const supplied=read('--index')
const pages=new Map()
if(supplied){
  const path=resolve(supplied),header=Buffer.alloc(HEADER)
  const fd=openSync(path,'r')
  try{
    if(!statSync(path).isFile()||statSync(path).size!==SIZE||readSync(fd,header)!==HEADER||
      createHash('sha256').update(header).digest('hex')!==PACK_HASH)throw Error('默认索引头部校验未通过')
  }finally{closeSync(fd)}
  files.set('/default.bimo',path)
  for(const route of ['/','/index.html','/minimal/']){
    const html=readFileSync(files.get(route),'utf8')
    pages.set(route,html.replace('<title>','<meta name="bimo-index" content="/default.bimo"><title>'))
  }
  digest.update(PACK_HASH)
}
const build=digest.update(swTemplate).update(String(args.includes('--solo'))).digest('hex').slice(0,20)
const script=swTemplate.replace('__BIMO_BUILD__',build).replace('__BIMO_FILES__',JSON.stringify(shell))
for(const [key,[size,hash]] of Object.entries(FILES)){
  const p=join(base,key)
  try{
    if(statSync(p).size!==size||createHash('sha256').update(readFileSync(p)).digest('hex')!==hash)throw Error()
  }catch{throw Error('Bimo 文件缺失或版本不符 '+key+'。请使用 --assets 指定完整资源目录。')}
  files.set('/assets/'+key,p)
}
const host='127.0.0.1'
const server=createServer((req,res)=>{
  function fail(code){res.writeHead(code);res.end()}
  if(req.headers.host!==host+':'+server.address().port)return fail(403)
  if(!['GET','HEAD'].includes(req.method))return fail(405)
  const url=req.url.split('?')[0]
  const nav=req.headers['sec-fetch-mode']==='navigate'&&req.headers['sec-fetch-dest']==='document'&&['/','/minimal/'].includes(url)
  if(!nav&&![undefined,'none','same-origin'].includes(req.headers['sec-fetch-site']))return fail(403)
  const sw=url==='/app-worker.js',path=files.get(url)
  if(!sw&&!path)return fail(404)
  const inline=sw?script:pages.get(url)
  const headers={'Content-Type':types[extname(sw?url:path)]||'application/octet-stream',
    'Cache-Control':'no-store','Cross-Origin-Resource-Policy':'same-origin','X-Content-Type-Options':'nosniff',
    'Content-Security-Policy':"default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
    'Content-Length':inline?Buffer.byteLength(inline):statSync(path).size}
  if(!args.includes('--solo'))Object.assign(headers,{'Cross-Origin-Embedder-Policy':'require-corp','Cross-Origin-Opener-Policy':'same-origin'})
  res.writeHead(200,headers)
  if(req.method==='HEAD')return res.end()
  if(inline)return res.end(inline)
  createReadStream(path).on('error',()=>res.destroy()).pipe(res)
})
server.on('error',e=>{
  if(e.code==='EADDRINUSE')console.error('本机端口已占用。请使用已启动的 Bimo 页面，或用 --port 指定另一端口。缓存按端口隔离。')
  else console.error(e.message)
  process.exitCode=1
})
server.listen(port,host,()=>{
  const url='http://'+host+':'+server.address().port+'/'
  console.log(url)
  if(args.includes('--open')&&process.platform==='darwin')spawn('/usr/bin/open',[url],{stdio:'ignore'})
})

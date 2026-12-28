#!/usr/bin/env node
// Reproduce the default floating-point projection from private frozen Bimo assets.
// Creates only a local derived file. The SDK package does not include its contents.
import {createHash} from 'node:crypto'
import {resolve,join} from 'node:path'
import {readFileSync,writeSync,openSync,closeSync} from 'node:fs'
import {FILES,REVISION} from '../src/pins.mjs'
import {INDEX_FORMAT} from '../src/cache.mjs'
import {Engine} from '../src/core.mjs'
import {Lexicon} from '../src/lexicon.mjs'
import {Solver,solve,teachers} from '../src/bank.mjs'
import {PACK_HASH,HEADER} from '../src/packed.mjs'
import {arch,endianness} from 'node:os'
const [root,path]=process.argv.slice(2)
if(!path||root==='--help'){
  console.log('bimo-index <asset-directory> <new-file.bimo>')
  process.exit(root==='--help'?0:1)
}
if(endianness()!=='LE')throw Error('需要小端 CPU '+arch())
const hash=x=>createHash('sha256').update(x).digest('hex')
const data={}
for(const [file,[size,digest]] of Object.entries(FILES)){
  const buf=readFileSync(join(root,file))
  if(buf.length!==size||hash(buf)!==digest)throw Error('Bimo 版本错误 '+file)
  data[file]=file.endsWith('.json')?JSON.parse(buf):buf
}
const base=data['base/base.safetensors']
const memory=new WebAssembly.Memory({initial:Math.ceil(base.length/65536)+1})
new Uint8Array(memory.buffer).set(base)
const wasm=name=>readFileSync(new URL('../src/'+name+'.wasm',import.meta.url))
const engine=await Engine.attach({memory,wasm:wasm('matvec'),vocab:data['base/vocabulary.json'],style:data['style/default.json']},0)
const lex=new Lexicon(engine.vocab,data['symbols/ids.json'],data['symbols/strokes.json'],data['extended/ids.json'])
const solver=new Solver({labels:lex.labels,groups:lex.groups,cols:lex.columns(),wasm:wasm('index-solo')})
await solver.build(1)
await solver.style(engine.base,async(type,n,opts)=>{
  const args={lo:0,hi:n,lane:0,...opts}
  if(type==='teachers')teachers(engine,solver.ctx,args)
  else solve(solver.ctx,args)
},console.log,false)
const header=Buffer.alloc(HEADER)
const meta={format:INDEX_FORMAT,revision:REVISION,style:'default',keys:[...lex.lookup.keys()],bytes:solver.byteLength,hashes:[]}
const fd=openSync(resolve(path),'wx',0o600)
function write(buf,pos){
  let used=0
  while(used<buf.byteLength)used+=writeSync(fd,buf,used,buf.byteLength-used,pos+used)
}
try{
  for(let i=0;i<meta.keys.length;i+=128){
    const block=solver.project(i,Math.min(128,meta.keys.length-i))
    for(let j=0;j<block.length;j+=15360)meta.hashes.push(hash(block.subarray(j,j+15360)))
    write(Buffer.from(block.buffer,block.byteOffset,block.byteLength),header.length+i*15360)
  }
  const body=Buffer.from(JSON.stringify(meta))
  if(4+body.length+15*15360>header.length)throw Error('索引元数据溢出')
  header.writeUInt32LE(body.length)
  body.copy(header,4)
  for(const [i,ref] of solver.refs.entries())Buffer.from(ref.buffer,ref.byteOffset,ref.byteLength).copy(header,header.length-(15-i)*15360)
  if(hash(header)!==PACK_HASH)throw Error('当前计算结果与 Bimo 索引不匹配，禁止载入此文件')
  write(header,0)
}finally{closeSync(fd)}
console.log(JSON.stringify({header:hash(header),bytes:header.length+meta.bytes,features:meta.keys.length,pages:meta.hashes.length}))

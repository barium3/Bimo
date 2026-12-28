import {LocalAssets,lock,sha} from './cache.mjs'
import {Pages,PageFault,projectBatch} from './pages.mjs'
import {lane,joined} from './pool.mjs'
import {transfer} from './transfer.mjs'
import {buildIndex} from './build.mjs'
let io,refreshIndex=false
import {Engine,codeVector} from './core.mjs'
import {Bank,resources} from './bank.mjs'
let engine,lanes=[],res,bank,busy=false,latest=null,active=0,abort
const halt=()=>{throw new DOMException('书写已取消','AbortError')}
const tick=()=>new Promise(r=>setTimeout(r,0))
async function init(max,config){
  io=await LocalAssets.create(config)
  if(io.mode==='auto')io.indexURL=config?.indexURL
  refreshIndex=io.mode==='refresh'
  const n=crossOriginIsolated&&typeof SharedArrayBuffer==='function'&&typeof Worker==='function'?Math.min(max,navigator.hardwareConcurrency||4):1
  let last=-1
  engine=await Engine.load(p=>{
    const percent=Math.floor(p*100)
    if(percent!==last)postMessage({percent:last=percent})
  },n,io)
  if(n>1){
    try{
      lanes=Array.from({length:n},(_,i)=>lane(i))
      await Promise.all(lanes.map(l=>l.call('init',{bundle:engine.bundle,lane:l.index})))
      abort=new Int32Array(new SharedArrayBuffer(4))
    }catch(e){
      lanes.forEach(l=>l.close());lanes=[]
    }
  }
  // All small data packs are now resident, the large analytic index remains lazy.
  res=await resources(lanes.length>1,io)
  postMessage({ready:true,base:Array.from(engine.base),chars:[...engine.vocab.keys()],
    structural:Object.keys(res.strokes).filter(c=>!engine.vocab.has(c)),
    info:{cache:io.snapshot(),loadMs:engine.loadMs,wasmBytes:engine.bytes,workers:lanes.length||1,isolated:crossOriginIsolated}})
}
function validatePrefix(rows,items,continuous,independent){
  if(!rows.length)return
  if(rows.length>items.length||(!continuous&&!independent&&items.length!==1))throw Error('多字前缀需要匹配的目标及连续书写模式')
  let prev=0
  for(const [i,r] of rows.entries()){
    const meta=items[i].meta
    if(r.space==='layout'||(r.char??r.character??meta.char)!==meta.char||(meta.query&&r.ids&&r.ids!==meta.ids))
      throw Error('前缀字名、结构或坐标空间不匹配')
    if(continuous&&rows.length>1&&r.via&&r.row==null)throw Error('连续书写需要共享坐标的前缀')
    r.row??=prev
    if(!Number.isInteger(r.row)||r.row<prev||r.row>prev+(i?1:0))throw Error('前缀行号不连续')
    prev=r.row
    if(!Array.isArray(r.ink)||!r.ink.length||r.ink.length>550||r.ink[0]?.[2]!==1||
      r.ink.some(p=>!Array.isArray(p)||p.length!==3||p.some(v=>typeof v!=='number'||!Number.isFinite(Math.fround(v)))||![0,1].includes(p[2])))throw Error('需要 1 至 550 个 [x,y,起笔标记] 点，首点必须起笔')
  }
}
async function write(req){
  const {id,tokens,live,style,continuous,prefix,partial,independent}=req
  const check=()=>{if(active!==id)halt()}
  const stage=message=>postMessage({id,stage:message})
  const start=performance.now(),code=codeVector(style,engine.base)
  const name=engine.base.every((x,i)=>x===code[i])?'default':'custom'
  const structural=req.prepare||tokens.some(t=>!engine.vocab.has(t.char))
  if(structural&&!bank){
    stage('读取部件特征')
    bank=new Bank(engine,res)
    let restore=null
    if(io.db&&!refreshIndex){
      try{restore=await new Pages(io,'default','default').restore()}catch(e){io.warning(e)}
    }
    if(restore)bank.lex.lookup=new Map(restore.keys.map((k,i)=>[k,i]))
    else bank.cols=bank.lex.columns()
  }
  const items=tokens.map((t,i)=>{
    if(engine.vocab.has(t.char))return {id:engine.vocab.get(t.char),meta:{...t,via:'native'}}
    try{const r=bank.lex.record(t);return {record:r,meta:r.meta}}
    catch(e){throw Error('第 '+(i+1)+' 个单元　'+e.message)}
  })
  validatePrefix(prefix,items,continuous,independent)
  let rebuilt=false,indexSource='none',buildMode=null
  if(structural){
    const kind=name==='default'?'default':'custom'
    const persistent=io.db&&(kind==='default'||io.cacheStyles)
    const signature=kind==='default'?'default':await sha(code)
    const rebuild=async force=>{
      check()
      if(!force&&!refreshIndex&&bank.code?.every((v,i)=>v===code[i])){indexSource='memory';return}
      bank.pages?.release()
      const recycle=bank.coef
      bank.code=null;bank.pages=null;bank.coef=null
      const pages=persistent?new Pages(io,kind,signature):null
      if(!force&&!refreshIndex&&pages){
        try{
          let saved=await pages.restore(),imported=false
          if(!saved&&kind==='default'&&io.indexURL&&io.hits+io.stored===7){
            check()
            stage('载入本地预建索引')
            try{
              saved=(await transfer({indexURL:io.indexURL})).meta
              pages.meta=saved
              imported=true
            }catch(e){
              io.warnings.push('预建索引不可用，将从原始资源构建。'+e.message)
              io.indexURL=null
            }
          }
          if(saved){
            recycle?.buffer.transfer?.(0)
            bank.refs=saved.refs
            bank.lex.lookup=new Map(saved.keys.map((k,i)=>[k,i]))
            bank.pages=pages
            bank.code=code.slice()
            bank.cols=null
            indexSource=imported?'bundle':'indexeddb'
            return
          }
        }catch(e){io.warning(e)}
      }
      check()
      refreshIndex=false
      const cols=bank.cols||bank.lex.columns()
      bank.cols=null
      const {labels,groups}=bank.lex
      const output=await buildIndex({engine,lanes,stage,code,cols,labels,groups,
        wasm:res.wasm,keys:[...bank.lex.lookup.keys()],pages,check,recycle})
      check()
      if(output.warning)io.warning(output.warning)
      if(output.meta){
        pages.meta=output.meta
        bank.pages=pages
        bank.refs=output.meta.refs
      }else{
        bank.coef=output.coef
        bank.refs=output.refs
      }
      bank.code=code.slice()
      rebuilt=true
      buildMode=output.mode
      indexSource='built'
    }
    const run=async()=>{
      await rebuild(false)
      check()
      try{await projectBatch(bank,items)}
      catch(e){
        if(!(e instanceof PageFault)&&!(e instanceof DOMException))throw e
        stage('重新建立损坏的结构索引')
        await rebuild(true)
        await projectBatch(bank,items)
      }
    }
    if(persistent)await lock(kind,run)
    else await run()
    for(const item of items)delete item.record
    check()
    stage('正在书写')
  }
  const prep=performance.now()-start
  const metrics=()=>({elapsed:performance.now()-start,prep,rebuilt,buildMode,structural:!!structural,indexSource,
    persisted:!!bank?.pages,indexBytes:(bank?.pages?.resident??bank?.coef?.byteLength??0)+(bank?.refs?.length||0)*3840*4,
    pageReads:bank?.pages?.reads??0,pageHits:bank?.pages?.hits??0,cache:io.snapshot()})
  if(req.prepare){postMessage({id,rows:[],stats:metrics()});return}
  const rows=items.map(({meta})=>({...meta,style:name}))
  let first,flushIndex=0
  const pending=items.map(()=>[]),finished=new Set()
  function send(index,points){
    if(!live||active!==id)return
    if(index>flushIndex){pending[index].push(...points);return}
    if(points.length)postMessage({id,batch:points.map(point=>({index,point}))})
  }
  function complete(index,result){
    Object.assign(rows[index],result)
    finished.add(index)
    if(live){
      while(flushIndex<rows.length){
        send(flushIndex,pending[flushIndex].splice(0))
        if(!finished.has(flushIndex))break
        flushIndex++
      }
    }
  }
  async function serial(it,base){
    let last=performance.now(),chunk=[],idx=0
    for(const s of it){
      first??=performance.now()-start
      const i=s.index+base
      if(s.result){
        if(chunk.length)send(idx,chunk)
        chunk=[]
        complete(i,s.result)
      }else if(live){
        idx=i;chunk.push(s.point)
        if(chunk.length>=8||s.point[2]){send(i,chunk);chunk=[]}
      }
      if(performance.now()-last>=30){await tick();check();last=performance.now()}
    }
  }
  if(continuous||(!independent&&prefix.length)){
    await serial(engine.page(items,code,prefix,partial),0)
    for(let i=0;i<prefix.length-Number(partial);i++){
      if(prefix[i].cap)rows[i].cap=true
      if(prefix[i].style)rows[i].style=prefix[i].style
    }
  }else{
    const fixed=prefix.length-Number(partial)
    for(let i=0;i<fixed;i++){
      const r=prefix[i]
      send(i,r.ink)
      complete(i,{...r,given:r.ink.length})
      if(items.length>1)delete rows[i].row
    }
    if(partial){
      await serial(engine.page([items[fixed]],code,[{...prefix[fixed],row:0}],true),fixed)
      if(items.length>1)delete rows[fixed].row
    }
    const uniq=new Map()
    for(let i=prefix.length;i<items.length;i++){
      const item=items[i], key=JSON.stringify([item.meta.via,item.meta.ids||item.meta.char])
      if(!uniq.has(key))uniq.set(key,[])
      uniq.get(key).push(i)
    }
    const jobs=[...uniq.values()]
    // First glyph has playback priority. Start long tasks early to avoid a slow tail.
    const weight=([i])=>res.strokes[items[i].meta.char]?.length||items[i].meta.strokes||1
    const rest=jobs.splice(1).sort((a,b)=>weight(b)-weight(a))
    jobs.push(...rest)
    const run=async l=>{
      while(jobs.length){
        check()
        const [i,...copies]=jobs.shift(),item=items[i]
        let r
        if(l){
          r=await l.call('glyph',{item,code,live,abort,serial:id},pts=>{first??=performance.now()-start;send(i,pts)})
          check()
          if(!r)halt()
        }else{
          const ctx=engine.context(code)
          const it=engine.trace(item.plan||engine.native(item.id,ctx.style),ctx.delta)
          const ink=[];let cur,prev=performance.now()
          while(!(cur=it.next()).done){
            first??=performance.now()-start
            ink.push(cur.value);send(i,[cur.value])
            if(performance.now()-prev>=30){await tick();if(active!==id)it.return();check();prev=performance.now()}
          }
          r={ink,cap:cur.value}
        }
        complete(i,r)
        for(const j of copies){
          const ink=r.ink.map(p=>p.slice())
          send(j,ink);complete(j,{...r,ink})
        }
      }
    }
    await joined((lanes.length?lanes:[null]).map(run))
  }
  check()
  postMessage({id,rows,stats:{...metrics(),first}})
}
async function drain(){
  if(busy)return
  busy=true
  try{
    while(latest){
      const req=latest;latest=null
      try{await write(req)}catch(e){if(req.id===active)postMessage({id:req.id,error:e.message})}finally{engine.arena=null}
    }
  }finally{busy=false}
}
onmessage=({data})=>{
  if(data.init){init(data.max,data.config).catch(e=>postMessage({error:e.message}));return}
  active=data.id
  if(abort)Atomics.store(abort,0,active)
  latest=data.cancel?null:data
  drain()
}

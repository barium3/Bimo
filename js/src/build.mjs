import {Solver,teachers,solve} from './bank.mjs'
import {joined} from './pool.mjs'

// A disposable isolate owns every view of the large WASM solver. Browsers need not
// collect the long-lived inference workers to release it, even on repeated style changes.
export async function compute({engine,lanes,stage,check,code,keys,pages,recycle,receive,...data}){
  const solver=new Solver(data)
  async function distribute(type,n,options){
    check()
    if(type==='teachers'&&receive)return receive(solver.ctx)
    if(!lanes.length){
      const args={lo:0,hi:n,lane:0,...options}
      return type==='solve'?solve(solver.ctx,args):teachers(engine,solver.ctx,args)
    }
    await joined(lanes.map(({call,index:i})=>call(type,{lo:Math.floor(n*i/lanes.length),hi:Math.floor(n*(i+1)/lanes.length),lane:i,...options})))
  }
  let warning
  try{
    const spec=await solver.build(lanes.length||1)
    await joined(lanes.map(l=>l.call('attach',spec)))
    check()
    await solver.style(code,distribute,stage,!!receive||lanes.length>0)
    check()
    if(pages){
      try{
        stage('保存结构索引')
        await pages.save(solver,solver.refs,keys)
        return {meta:pages.meta}
      }catch(e){warning={name:e.name}}
    }
    const coef=solver.copy(recycle)
    return {coef,refs:solver.refs,warning}
  }finally{
    await joined(lanes.map(l=>l.call('detach')))
  }
}

export async function buildIndex(options){
  const {engine,lanes,stage,check,pages,recycle,...data}=options
  let worker,ready=false
  try{
    worker=new Worker(new URL('./builder.mjs',import.meta.url),{type:'module'})
    const result=await new Promise((resolve,reject)=>{
      worker.onerror=e=>{e.preventDefault();reject(Error(e.message||'无法启动索引线程'))}
      worker.onmessage=({data:msg})=>{
        try{
          if(msg.ready){
            ready=true
            check()
            // A solo WebAssembly.Memory cannot be shared. The existing engine
            // supplies small transferable target batches while the builder factors.
            const transfer=recycle?[recycle.buffer]:[]
            worker.postMessage({...data,bundle:lanes.length?engine.bundle:null,
              count:lanes.length,recycle,cache:pages?{store:pages.store,style:pages.style}:null},transfer)
            if(!lanes.length)sendTargets(worker,engine,data,check).catch(reject)
          }else if(msg.stage){check();stage(msg.stage)}
          else if(msg.error)reject(Error(msg.error))
          else resolve(msg.output)
        }catch(e){reject(e)}
      }
    })
    return {...result,mode:'worker'}
  }catch(e){
    if(ready)throw e
    // Embedded pages without a service worker may lose their host after load.
    // All kernels needed to run in the original inference pool are still local.
    return {...await compute(options),mode:'inline'}
  }finally{worker?.terminate()}
}

// Hand off 64 targets at a time, yielding between batches for cancellation.
// No second model, engine or decoder is allocated on non-isolated pages.
async function sendTargets(worker,engine,{labels,code},check){
  const step=64
  for(let first=0;first<labels.length;first+=step){
    check()
    const subset=labels.slice(first,first+step),n=subset.length
    const h=new Float32Array(n*3840)
    teachers(engine,{h,spec:{n,labels:subset}},{code,lo:0,hi:n})
    worker.postMessage({first,h},[h.buffer])
    await new Promise(r=>setTimeout(r,0))
  }
}

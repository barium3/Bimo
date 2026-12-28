import {compute} from './build.mjs'

import {Pages} from './pages.mjs'
import {openDB} from './cache.mjs'
import {lane,joined} from './pool.mjs'

onmessage=async({data:{bundle,count,cache,...args}})=>{
  const lanes=[]
  let db
  try{
    for(let i=0;i<count;i++)lanes.push(lane(i))
    const receive=count?null:targetStream(args.labels.length)
    await joined(lanes.map(l=>l.call('init',{bundle,lane:l.index})))
    if(cache)try{db=await openDB()}catch{}
    const pages=db?new Pages({db,indexMiB:1},cache.store,cache.style):null
    const output=await compute({...args,receive,lanes,pages,stage:stage=>postMessage({stage}),check:()=>{}})
    if(cache&&!db)output.warning={name:'IndexedDB'}
    postMessage({output},output.coef?[output.coef.buffer]:[])
  }catch(e){postMessage({error:e.message})}
  finally{db?.close();for(const l of lanes)l.close();self.close()}
}
postMessage({ready:true})

// Set the receiver before the first await. The first batches can arrive while
// the solver is loading. postMessage preserves ordering for this dedicated port.
function targetStream(total){
  const pending=[]
  let target,expected=0,done,fail
  const ready=new Promise((resolve,reject)=>{done=resolve;fail=reject})
  function accept({first,h}){
    if(!target){pending.push({first,h});return}
    const n=h.length/3840
    if(first!==expected||first+n>total)return fail(Error('原生字规划次序无效'))
    for(let j=0;j<3840;j+=128)
      target.h.set(h.subarray(j*n,(j+128)*n),j*target.spec.n+first*128)
    h.buffer.transfer?.(0)
    expected+=n
    if(expected===total)done()
  }
  self.onmessage=({data})=>accept(data)
  return ctx=>{target=ctx;for(const part of pending)accept(part);pending.length=0;return ready}
}

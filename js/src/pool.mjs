export function lane(index){
  const w=new Worker(new URL('./lane.mjs',import.meta.url),{type:'module'})
  const call=(type,payload,stream)=>new Promise((resolve,reject)=>{
    w.onmessage=({data})=>{
      if(data.points)return stream?.(data.points)
      if(data.error)return reject(Error(data.error))
      resolve(data.value)
    }
    w.onerror=e=>{e.preventDefault();reject(Error(e.message||'并行线程不可用'))}
    w.postMessage({type,payload})
  })
  return {call,index,close:()=>w.terminate()}
}
export async function joined(tasks){
  const all=await Promise.allSettled(tasks)
  const bad=all.find(r=>r.status==='rejected')
  if(bad)throw bad.reason
}

// A short-lived worker owns temporary network, digest and structured clone buffers.
export async function transfer(config){
  const worker=new Worker(new URL('./loader.mjs',import.meta.url),{type:'module'})
  try{
    return await new Promise((resolve,reject)=>{
      worker.onerror=e=>{e.preventDefault();reject(Error('载入线程不可用'))}
      worker.onmessage=({data})=>{
        if(data.error)return reject(Error(data.error))
        resolve(data)
      }
      worker.postMessage(config)
    })
  }finally{worker.terminate()}
}

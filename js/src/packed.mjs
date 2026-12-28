// Public identity of the optional private Bimo default projection. The canonical
// header binds feature order, all centers and every body's per-page digest.
import {INDEX_FORMAT,sha} from './cache.mjs'
import {REVISION} from './pins.mjs'
export const HEADER=1048576, SIZE=144679936
export const PACK_HASH='530d8a988fe1fc55852d15f9c581b50118fc57d66a5453b6b521405dcc9c29bd'
export async function importDefault(pages,url){
  const response=await fetch(url,{cache:'no-store',redirect:'error',credentials:'same-origin'})
  if(!response.ok||!response.body)throw Error('无法载入默认索引')
  const reader=response.body.getReader()
  let chunk,at=0,received=0
  async function read(n){
    const part=new Uint8Array(n)
    for(let pos=0;pos<n;){
      if(!chunk||at===chunk.length){
        const r=await reader.read()
        if(r.done)throw Error('预建索引不完整')
        chunk=r.value;at=0
        received+=chunk.length
        if(received>SIZE)throw Error('预建索引超长')
      }
      const len=Math.min(n-pos,chunk.length-at)
      part.set(chunk.subarray(at,at+len),pos)
      at+=len;pos+=len
    }
    return part.buffer
  }
  try{
    const header=await read(HEADER)
    if(await sha(header)!==PACK_HASH)throw Error('预建索引版本或校验失败')
    const meta=JSON.parse(new TextDecoder().decode(new Uint8Array(header,4,new DataView(header).getUint32(0,true))))
    if(meta.revision!==REVISION||meta.format!==INDEX_FORMAT||meta.style!=='default'||pages.store!=='default'||meta.bytes!==SIZE-HEADER)
      throw Error('预建索引与权重不匹配')
    const refs=Array.from({length:15},(_,i)=>new Float32Array(header,HEADER-(15-i)*15360,3840).slice())
    const source={byteLength:meta.bytes,expected:meta.hashes,
      async project(start,count){
        const block=await read(count*15360)
        if(start+count===meta.keys.length&&!(await reader.read()).done)throw Error('预建索引超长')
        return new Float32Array(block)
      }}
    await pages.save(source,refs,meta.keys)
    return pages.meta
  }finally{await reader.cancel().catch(()=>{})}
}

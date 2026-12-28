// Rows of X^T U stay in their original feature order. Each page is four exact FP32 rows.
// The commit record is written only after all pages have reached IndexedDB.
import {INDEX_FORMAT,sha,getMany,putMany,wipe} from './cache.mjs'
import {REVISION} from './pins.mjs'
const WIDTH=12*320, ROWS=4, BLOCK=WIDTH*ROWS, FEATURES=9351
const textBytes=value=>new TextEncoder().encode(JSON.stringify(value))
async function fingerprint(meta){
  const {format,revision,style,keys,hashes,refs,bytes}=meta
  const centers=await Promise.all(refs.map(v=>sha(v)))
  return sha(textBytes([format,revision,style,keys,hashes,centers,bytes]))
}
export class PageFault extends Error {}
export class Pages {
  constructor(io,store,style){
    this.io=io;this.store=store;this.style=style
    this.cap=Math.floor(io.indexMiB*1048576/(BLOCK*4))
    this.hot=new Map()
    this.reads=0
    this.hits=0
  }
  get resident(){return this.hot.size*BLOCK*4}
  release(){
    for(const page of this.hot.values())page.buffer.transfer?.(0)
    this.hot.clear()
  }
  async restore(){
    const [meta]=await getMany(this.io.db,this.store,['manifest'])
    if(!meta||meta.format!==INDEX_FORMAT||meta.revision!==REVISION||meta.style!==this.style||
      meta.keys?.length!==FEATURES||meta.hashes?.length!==Math.ceil(FEATURES/ROWS)||
      meta.refs?.length!==15||!meta.refs.every(r=>r instanceof Float32Array&&r.length===WIDTH)||
      meta.digest!==await fingerprint(meta))return null
    this.meta=meta
    return meta
  }
  async save(table,refs,keys){
    const meta={format:INDEX_FORMAT,revision:REVISION,style:this.style,keys,refs,bytes:table.byteLength,hashes:[]}
    const db=this.io.db,name=this.store
    await wipe(db,name)
    try{
      const rows=table.byteLength/(4*WIDTH)
      // Pipeline projection with hashing and IDB writes. At most two ~2 MiB
      // batches are live. Wait for any in-flight transaction before rollback.
      let commit=Promise.resolve()
      try{
        for(let first=0;first<rows;first+=ROWS*32){
          const block=await table.project(first,Math.min(ROWS*32,rows-first))
          const pending=[]
          for(let base=0;base<block.length;base+=BLOCK){
            const page=block.slice(base,base+BLOCK)
            pending.push([first/ROWS+base/BLOCK,page])
          }
          const hashes=Promise.all(pending.map(([,a])=>sha(a)))
          const [,digests]=await Promise.all([commit,hashes])
          if(table.expected){
            block.buffer.transfer?.(0)
            if(digests.some((hash,i)=>hash!==table.expected[first/ROWS+i]))throw new PageFault('预建索引内容校验失败')
          }
          meta.hashes.push(...digests)
          commit=putMany(db,name,pending).finally(()=>{
            for(const [,page] of pending)page.buffer.transfer?.(0)
          })
          // While awaiting the next network block a denied write may already
          // reject. Observe it here, then propagate it through the join above.
          commit.catch(()=>{})
        }
      }finally{await commit}
      meta.digest=await fingerprint(meta)
      await putMany(db,name,[['manifest',meta]])
      this.meta=meta
    }catch(e){await wipe(db,name).catch(()=>{});throw e}
  }
  async load(keys){
    const missing=[],found=new Map()
    for(const k of keys){
      const page=this.hot.get(k)
      if(page){
        this.hot.delete(k);this.hot.set(k,page);this.hits++
        found.set(k,page)
      }else missing.push(k)
    }
    if(missing.length){
      const pages=await getMany(this.io.db,this.store,missing)
      await Promise.all(pages.map(async(v,i)=>{
        const key=missing[i]
        if(!(v instanceof Float32Array)||v.length!==Math.min(BLOCK,FEATURES*WIDTH-key*BLOCK)||await sha(v)!==this.meta.hashes[key])
          throw new PageFault('结构缓存缺页或校验失败')
      }))
      pages.forEach((a,i)=>{
        this.reads++
        this.hot.set(missing[i],a);found.set(missing[i],a)
        if(this.hot.size>this.cap){
          const oldest=this.hot.keys().next().value
          // The smallest configured LRU may hold fewer than one read batch.
          if(!found.has(oldest))this.hot.get(oldest).buffer.transfer?.(0)
          this.hot.delete(oldest)
        }
      })
    }
    return found
  }
}
// Consume a batch in ascending feature order, sharing pages even across different characters.
export async function projectBatch(bank,items){
  const groups=new Map(),records=[]
  for(const item of items){
    if(!item.record)continue
    const u=item.record.rows.map(row=>{
      const out=new Float32Array(WIDTH)
      for(const [name,x] of row){
        const idx=bank.lex.lookup.get(name)
        if(idx===undefined)continue
        const k=Math.floor(idx/ROWS)
        if(!groups.has(k))groups.set(k,[])
        groups.get(k).push([idx,Math.fround(x),out])
      }
      return out
    })
    records.push([item,u])
  }
  const sorted=[...groups.keys()].sort((a,b)=>a-b)
  for(let i=0;i<sorted.length;i+=32){
    const keys=sorted.slice(i,i+32)
    const pages=bank.pages?await bank.pages.load(keys):null
    for(const k of keys){
      const coef=pages?pages.get(k):bank.coef
      for(const [idx,x,out] of groups.get(k).sort((a,b)=>a[0]-b[0])){
        const base=(pages?idx%ROWS:idx)*WIDTH
        for(let j=0;j<WIDTH;j++)out[j]+=coef[base+j]*x
      }
      if(pages&&!bank.pages.hot.has(k))coef.buffer.transfer?.(0)
    }
  }
  for(const [item,u] of records)item.plan=bank.project(item.record,u)
}

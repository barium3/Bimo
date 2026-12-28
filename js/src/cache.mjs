// Model bytes and derived coefficients live in different stores. Ink is never stored here.
import {FILES,REVISION} from './pins.mjs'
export const CACHE_VERSION='bimo-js/1/'+REVISION
export const INDEX_FORMAT='bimo-fp32-s4-1'
const sets=['assets','default','custom']
const empty=()=>({revision:REVISION,available:false,assets:0,assetBytes:0,indexBytes:0,defaultReady:false,customReady:false})
export async function sha(bytes){
  if(!globalThis.crypto?.subtle)throw Error('Bimo 需要本机 localhost 或 HTTPS 环境来验证模型资源')
  const value=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))
  return Array.from(value,b=>b.toString(16).padStart(2,'0')).join('')
}
export function openDB(){
  return new Promise((resolve,reject)=>{
    const req=indexedDB.open(CACHE_VERSION,1)
    req.onupgradeneeded=()=>{for(const s of sets)req.result.createObjectStore(s)}
    req.onsuccess=()=>{
      const db=req.result
      db.onversionchange=()=>db.close()
      resolve(db)
    }
    req.onerror=()=>reject(req.error)
    req.onblocked=()=>reject(Error('缓存被另一个标签页占用'))
  })
}
export async function lock(name,fn){
  if(globalThis.navigator?.locks?.request)return navigator.locks.request(CACHE_VERSION+'/'+name,fn)
  return fn()
}
function transaction(db,name,mode,action){
  return new Promise((resolve,reject)=>{
    const t=db.transaction(name,mode)
    t.onabort=()=>reject(t.error||Error('缓存事务被中断'))
    const result=action(t.objectStore(name))
    t.oncomplete=()=>resolve(result?.map(req=>req.result))
  })
}
export const getMany=(db,store,keys)=>transaction(db,store,'readonly',s=>keys.map(k=>s.get(k)))
export const putMany=(db,store,rows)=>transaction(db,store,'readwrite',s=>{for(const [k,v] of rows)s.put(v,k)})
export const wipe=(db,name)=>transaction(db,name,'readwrite',s=>{s.clear()})
export async function cacheInfo(){
  let db
  const info=empty()
  try{
    db=await openDB()
    const [keys]=await transaction(db,'assets','readonly',s=>[s.getAllKeys()])
    for(const name of keys)if(Object.hasOwn(FILES,name)){info.assets++;info.assetBytes+=FILES[name][0]}
    for(const kind of sets.slice(1)){
      const [meta]=await getMany(db,kind,['manifest'])
      if(meta?.format===INDEX_FORMAT&&meta.revision===REVISION){
        info[kind+'Ready']=true
        info.indexBytes+=meta.bytes
      }
    }
    info.available=true
  }catch{}finally{db?.close()}
  return info
}
export async function clearCache({scope='all'}={}){
  const names={all:sets,index:sets.slice(1),assets:['assets'],custom:['custom']}
  if(!Object.hasOwn(names,scope))throw Error('无效的缓存范围')
  const db=await openDB()
  try{for(const name of names[scope])await lock(name,()=>wipe(db,name))}
  finally{db.close()}
}
export class LocalAssets {
  static async create({assets,cache='auto',cacheStyles=false,indexMiB=16}={}){
    const io=new LocalAssets()
    io.base=assets?new URL(assets):new URL('/assets/',location.href)
    if(io.base.origin!==location.origin||io.base.username||io.base.password||io.base.search||io.base.hash)
      throw Error('资源必须来自同源目录')
    if(!io.base.pathname.endsWith('/'))io.base.pathname+='/'
    Object.assign(io,{mode:cache,cacheStyles,indexMiB,hits:0,network:0,stored:0,warnings:[]})
    if(cache!=='off'){
      try{io.db=await openDB()}catch(e){io.warning(e)}
      if(cache==='offline'&&!io.db)throw Error('离线模式无法访问 IndexedDB')
    }
    return io
  }
  warning(e){
    const msg='浏览器缓存不可用或空间不足，已回退到内存。'+(e?.name||'')
    if(!this.warnings.includes(msg))this.warnings.push(msg)
  }
  snapshot(){
    return {revision:REVISION,mode:this.mode,available:!!this.db,hits:this.hits,network:this.network,
      stored:this.stored,warnings:this.warnings.slice()}
  }
  async read(name,progress){
    const [size,digest]=FILES[name]
    const verify=async b=>b instanceof ArrayBuffer&&b.byteLength===size&&await sha(b)===digest
    if(this.db&&this.mode!=='refresh'){
      try{
        const [b]=await getMany(this.db,'assets',[name])
        if(await verify(b)){this.hits++;progress?.(1);return b}
      }catch(e){this.warning(e)}
    }
    if(this.mode==='offline')throw Error('离线资源缺失或校验失败 '+name)
    const response=await fetch(new URL(name,this.base),{cache:'no-store',credentials:'same-origin',redirect:'error'})
    if(!response.ok)throw Error('无法读取 Bimo 资源 '+name+' ('+response.status+')')
    const bytes=new Uint8Array(size),reader=response.body.getReader()
    let pos=0
    for(;;){
      const {done,value}=await reader.read()
      if(done)break
      if(pos+value.length>size){await reader.cancel();throw Error('Bimo 资源长度不符 '+name)}
      bytes.set(value,pos);pos+=value.length;progress?.(pos/size)
    }
    if(pos!==size||!await verify(bytes.buffer))throw Error('Bimo 资源版本或 SHA-256 校验失败 '+name)
    this.network++
    if(this.db){
      try{await lock('assets',()=>putMany(this.db,'assets',[[name,bytes.buffer]]));this.stored++}
      catch(e){this.warning(e)}
    }
    return bytes.buffer
  }
  async json(key){return JSON.parse(new TextDecoder().decode(await this.read(key)))}
}

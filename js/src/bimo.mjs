import {cacheInfo,clearCache} from './cache.mjs'
export {REVISION} from './pins.mjs'
export const VERSION='0.1.0'
import {Layout,Result} from './layout.mjs'
import {tokenize} from './lexicon.mjs'
export {Layout,Result,tokenize}
function point(value){
  if(!(Array.isArray(value)||value instanceof Float32Array)||value.length!==128||!value.every(v=>typeof v==='number'&&Number.isFinite(Math.fround(v))))throw Error('风格向量需要 128 个有限数值')
  return Array.from(value,Math.fround)
}
function space(base){
  const resolve=x=>x==='default'||x===undefined?base.slice():point(x)
  return {resolve,
    interpolate(a,b,t=.5){
      if(!Number.isFinite(t)||t<0||t>1)throw Error('插值比例应在 0 至 1 之间')
      const y=resolve(b)
      return point(resolve(a).map((x,i)=>x*(1-t)+y[i]*t))
    },
    mix(vectors,weights=vectors.map(()=>1)){
      if(!vectors.length||weights.length!==vectors.length||weights.some(n=>!Number.isFinite(n)||n<0)||!weights.some(n=>n>0))throw Error('混合权重无效')
      const vs=vectors.map(resolve),s=weights.reduce((a,b)=>a+b)
      return point(base.map((_,j)=>vs.reduce((v,x,i)=>v+x[j]*weights[i]/s,0)))
    },
    distance(a,b){const v=resolve(b);return Math.hypot(...resolve(a).map((x,i)=>x-v[i]))},
    random({seed=crypto.getRandomValues(new Uint32Array(1))[0],amount=3,origin=base}={}){
      if(!Number.isInteger(seed)||seed<0||seed>4294967295||!Number.isFinite(amount))throw Error('探索参数无效')
      const v=base.map(()=>{seed=(Math.imul(1664525,seed)+1013904223)>>>0;return seed/2147483648-1})
      const scale=amount/Math.hypot(...v)
      return point(resolve(origin).map((x,i)=>x+scale*v[i]))
    }}
}
export class Bimo {
  static cacheInfo(){return cacheInfo()}
  static clearCache(options){return clearCache(options)}
  static async load({onProgress,workers=6,assets='/assets/',cache='auto',cacheStyles=false,indexMiB=16,indexURL,workerURL}={}){
    if(typeof Worker==='undefined')throw Error('Bimo.load 需要支持 Web Worker 的浏览器')
    if(!['auto','off','refresh','offline'].includes(cache)||typeof cacheStyles!=='boolean')throw Error('缓存参数无效')
    if(!Number.isInteger(indexMiB)||indexMiB<1||indexMiB>128)throw Error('indexMiB 应为 1 到 128 的整数')
    if(onProgress!=null&&typeof onProgress!=='function')throw Error('onProgress 需要函数')
    const config={assets:new URL(assets,document.baseURI).href,cache,cacheStyles,indexMiB}
    if(indexURL!=null){
      const url=new URL(indexURL,document.baseURI)
      if(url.origin!==location.origin||url.username||url.password||url.search||url.hash)throw Error('预建索引必须是同源文件')
      config.indexURL=url.href
    }
    if(!Number.isInteger(workers)||workers<1||workers>8)throw Error('workers 应为 1 至 8')
    return new Promise((resolve,reject)=>{
      const pen=new Bimo()
      const w=pen.worker=workerURL?new Worker(workerURL,{type:'module'}):new Worker(new URL('./worker.mjs',import.meta.url),{type:'module'})
      pen.serial=0
      w.onerror=e=>{
        const error=new Error(e.message||'浏览器无法启动模型线程')
        pen.job?.reject(error);pen.close();reject(error)
      }
      w.onmessage=({data})=>{
        if(data.percent!==undefined){
          try{onProgress?.(data.percent)}catch(e){pen.close();reject(e)}
          return
        }
        if(data.ready){
          pen.info=data.info
          pen.defaultStyle=Object.freeze(data.base)
          pen.style=space(pen.defaultStyle)
          pen.characters=Object.freeze(data.chars)
          pen.structural=Object.freeze(data.structural)
          pen.setStyle()
          return resolve(pen)
        }
        if(!data.id&&data.error){pen.close();return reject(Error(data.error))}
        if(!pen.job||data.id!==pen.job.id)return
        const {resolve:done,reject:fail,onPoint,onStage}=pen.job
        try{
          if(data.stage)return onStage?.(data.stage)
          if(data.batch){
            for(const {index,point} of data.batch){
              if(pen.job?.id!==data.id)return
              onPoint(point,index)
            }
            return
          }
        }catch(e){fail(e);pen.cancel();return}
        pen.job=null
        if(data.error)return fail(Error(data.error))
        pen.stats=data.stats
        done(data.rows)
      }
      w.postMessage({init:true,max:workers,config})
    })
  }
  async prepare({style=this.current,onStage}={}){
    if(!this.worker)throw Error('模型已关闭')
    if(onStage!==undefined&&typeof onStage!=='function')throw Error('onStage 需要函数')
    const vector=this.style.resolve(style)
    this.cancel()
    const id=++this.serial
    await new Promise((resolve,reject)=>{
      this.job={id,resolve,reject,onStage}
      this.worker.postMessage({id,prepare:true,tokens:[],prefix:[],style:vector})
    })
    return this.stats
  }
  getStyle(){return this.current.slice()}
  setStyle(style='default'){this.current=this.style.resolve(style);return this}
  explore(options){return this.style.random({origin:this.current,...options})}
  // Deliver points in text order, even when later glyphs finish first.
  async *stream(text,options={}){
    let wake,finished=false,failure=null,rows
    const queue=[]
    const notify=()=>{if(wake){wake();wake=null}}
    const task=this.write(text,{...options,onPoint:(point,index)=>{
      options.onPoint?.(point,index)
      queue.push({index,point});notify()
    }})
    const job=this.job
    task.then(v=>{rows=v},e=>{failure=e}).finally(()=>{finished=true;notify()})
    try{
      for(;;){
        if(queue.length){yield* queue.splice(0);continue}
        if(finished)break
        await new Promise(resolve=>{wake=resolve})
      }
      if(failure)throw failure
      return rows
    }finally{
      if(!finished&&job&&this.job===job)this.cancel()
    }
  }
  async compose(text,options={}){return (await this.write(text,{...options,compose:true}))[0]}
  async write(text,options={}){
    if(!this.worker)throw Error('模型已关闭')
    const {onPoint,onStage,compose=false,maxGlyphs=options.max_glyphs??64,prefix=null}=options
    const placement={}
    for(const [key,val] of Object.entries(options)){
      if(!['onPoint','onStage','compose','maxGlyphs','max_glyphs','style','continuous','prefix','partial','mapPunctuation','map_punctuation','layout'].includes(key))placement[key]=val
    }
    if([onPoint,onStage].some(f=>f!==undefined&&typeof f!=='function'))throw Error('回调参数应为函数')
    const saved=prefix instanceof Result?prefix:prefix?.schema_version?Result.from(prefix,this):null
    const old=saved?.metadata||{}
    const continuous=options.continuous??old.continuous??false
    const partial=options.partial??(saved?old.unfinished??false:prefix!=null)
    const mapPunctuation=options.mapPunctuation??options.map_punctuation??old.map_punctuation??false
    if([continuous,partial,mapPunctuation,compose].some(x=>typeof x!=='boolean'))throw Error('模式应为布尔值')
    const style=this.style.resolve(options.style??saved?.style??this.current)
    const inherit=options.layout==null&&!Object.keys(placement).length
    if(options.layout!=null&&(!(options.layout instanceof Object)||Array.isArray(options.layout)))throw Error('无效排版')
    const spec=inherit?saved?.spec??null:new Layout({...options.layout,...placement})
    const {tokens,flow}=tokenize(text,{layout:spec,mapPunctuation,maxGlyphs,compose})
    let rows=saved?saved.glyphs:prefix
    if(rows!=null){
      if(!Array.isArray(rows))rows=[rows]
      if(!rows.length)throw Error('前缀不能为空')
      if(Array.isArray(rows[0]))rows=[{ink:rows}]
    }else if(partial)throw Error('半字续写需要前缀')
    else rows=[]
    const independent=!!(saved&&!continuous&&!old.continuous)
    this.cancel()
    const id=++this.serial
    const result=await new Promise((resolve,reject)=>{
      this.job={id,resolve,reject,onPoint,onStage}
      this.worker.postMessage({id,tokens,style,live:!!onPoint,continuous,prefix:rows,partial,independent})
    })
    const meta={version:VERSION,model:'bimo-1',text,continuous,partial,map_punctuation:mapPunctuation,
      flow,prefix_units:rows.length,style:style.every((v,i)=>v===this.defaultStyle[i])?'default':'custom'}
    return new Result(result,style,meta,this,spec,inherit?saved?.steps:[])
  }
  cancel(){
    if(this.job){
      this.job.reject(new DOMException('书写已取消','AbortError'))
      this.job=null
      this.worker.postMessage({id:++this.serial,cancel:true})
    }
  }
  close(){this.cancel();this.worker?.terminate();this.worker=null}
}

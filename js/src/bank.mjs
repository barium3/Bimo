// Rebuild the native Bimo support index from frozen tensors and symbols.
// One shared bank per style. No saved glyph plans or per-target extension table.
import {Lexicon} from './lexicon.mjs'
const F=Math.fround,D=320,H=12*D,W=128
const vec=n=>new Float32Array(n)
const dot=(a,b)=>{let s=0;for(let i=0;i<a.length;i++)s+=a[i]*b[i];return s}
function mean(a){
  const out=vec(D)
  for(let i=0;i<D;i++){let s=0;for(let j=i;j<a.length;j+=D)s+=a[j];out[i]=s/12}
  return out
}
function norm(x){
  const n=x.length
  let m=0,v=0
  for(let i=0;i<n;i++)m+=x[i]
  m/=n
  for(let i=0;i<n;i++)v+=(x[i]-m)**2
  const scale=1/Math.sqrt(v/n+1e-5)
  return x.map(a=>(a-m)*scale)
}
export async function resources(shared,io){
  const get=async name=>{
    const r=await fetch(new URL(name,import.meta.url),{cache:'no-store'})
    if(!r.ok)throw Error('结构资源载入失败 '+name)
    return name.endsWith('.json')?r.json():r.arrayBuffer()
  }
  const [ids,strokes,extended,buf,wasm]=await Promise.all([
    io.json('symbols/ids.json'),io.json('symbols/strokes.json'),io.json('extended/ids.json'),
    io.read('structure/planner.safetensors'),get(shared?'index.wasm':'index-solo.wasm')
  ])
  const off=Number(new DataView(buf).getBigUint64(0,true))+8
  const data=JSON.parse(new TextDecoder().decode(new Uint8Array(buf,8,off-8))),weights={}
  for(const [k,{data_offsets:[a,b],dtype}] of Object.entries(data)){
    if(dtype!=='F32')throw Error('规划器权重不兼容')
    weights[k]=new Float32Array(buf,off+a,(b-a)/4)
  }
  return {ids,strokes,extended,weights,wasm}
}
export async function attachIndex(spec){
  const {instance}=await WebAssembly.instantiate(spec.wasm,{env:{__linear_memory:spec.memory,
    __indirect_function_table:new WebAssembly.Table({element:'anyfunc',initial:1})}})
  return {spec,ops:instance.exports,h:new Float64Array(spec.memory.buffer,spec.h,spec.n*H)}
}
export function teachers(engine,ctx,{code,lo,hi}){
  const {h,spec}=ctx,style=engine.linear('glyph_style',code)
  const bias=engine.weights['norm.bias'],weight=engine.weights['norm.weight']
  for(let i=lo;i<hi;i++){
    engine.begin()
    const rows=engine.native(spec.labels[i],style)
    // The teacher result was formerly stored in Float32Array first.
    let col=0
    for(const row of rows)for(let j=0;j<D;j++,col++){
      const at=((col>>>7)*spec.n+i)*W+(col&127)
      h[at]=F(F(row[j]-bias[j])/weight[j])
    }
  }
  engine.arena=null
}
export function solve(ctx,{lo,hi,lane}){
  const {ops,spec:s}=ctx
  for(let p=lo;p<hi;p++)ops.solve(s.g,s.n,s.h+p*s.n*W*8,W,s.scratch+lane*4096)
}
export class Bank {
  constructor(engine,resources){
    this.engine=engine;this.res=resources
    const {ids,strokes,extended}=resources
    this.lex=new Lexicon(engine.vocab,ids,strokes,extended)
    this.pages=null
  }
  layer(k,x,activation=false){
    const w=this.res.weights[k+'.weight'],b=this.res.weights[k+'.bias'],n=x.length,y=vec(w.length/n)
    for(let i=0;i<y.length;i++){
      let s=b?.[i]||0
      for(let j=0;j<n;j++)s+=x[j]*w[i*n+j]
      y[i]=activation?s/(1+Math.exp(-s)):s
    }
    return y
  }
  project({z,layout},u){
    const ref=this.refs[layout],sigma=vec(12)
    for(let i=0;i<12;i++){
      const r=ref.subarray(i*D,i*D+D)
      sigma[i]=Math.sqrt(Math.max(.025,1-dot(r,r)/D))
    }
    u.forEach((out,i)=>{
      for(let j=0;j<H;j++)out[j]=(i?out[j]:out[j]-ref[j])/sigma[Math.floor(j/D)]
    })
    const mu=u.map(mean),rms=a=>Math.sqrt(Math.max(1e-8,dot(a,a)/a.length))
    const sim=[[1,2],[1,4],[2,4]].map(([i,j])=>dot(mu[i],mu[j])/(Math.max(1e-12,Math.sqrt(dot(mu[i],mu[i])))*Math.max(1e-12,Math.sqrt(dot(mu[j],mu[j])))))
    const obs=new Float32Array([...z,...u.map(rms),...mu.map(rms),...sim])
    const hidden=this.layer('gate.0',obs,true),logits=this.layer('gate.4',this.layer('gate.2',hidden,true))
    const gate=(i,k)=>Math.exp((i===12?.78:.86)*Math.tanh(logits[i*8+k]))
    const y=vec(H),avg=vec(D)
    for(let k=0;k<6;k++){
      const w=gate(12,k)
      for(let j=0;j<D;j++)avg[j]+=mu[k][j]*w
      for(let i=0;i<12;i++){
        const pref=this.res.weights.pref[i]
        const g=gate(i,k)*(1+(k===1?.65:k===2?-.65:0)*pref)
        for(let j=i*D;j<(i+1)*D;j++)y[j]+=u[k][j]*g
      }
    }
    const role=this.layer('role',hidden),corr=this.layer('down',this.layer('up',avg).map((x,i)=>x*Math.tanh(role[i])))
    const m=mean(y),a=.5+.25*Math.tanh(logits[102])
    for(let j=0;j<H;j++){const k=j%D;y[j]+=a*(avg[k]-m[k])+corr[k]}
    const center=mean(y)
    for(let i=0;i<12;i++){
      const row=y.subarray(i*D,i*D+D)
      const r=this.layer('target',this.layer('source',row.map((v,j)=>v-center[j])))
      for(let j=0;j<D;j++)row[j]+=.5*r[j]
      const mag=.90+.34*Math.tanh(logits[i*8+6]+logits[103])
      const scale=Math.sqrt(D)*mag*sigma[i]/Math.max(Math.sqrt(dot(row,row)),1e-6)
      for(let j=0;j<D;j++)row[j]*=scale
    }
    const core=mean(y)
    return Array.from({length:12},(_,i)=>{
      const out=vec(D),g=1+.30*Math.tanh(logits[i*8+7])
      for(let j=0;j<D;j++)out[j]=ref[i*D+j]+core[j]+(y[i*D+j]-core[j])*g
      return this.engine.norm('norm',norm(out))
    })
  }
}

// Temporary solve workspace never becomes part of a live Bank.
export class Solver {
  constructor({cols,labels,groups,wasm}){
    Object.assign(this,{cols,labels,groups,wasm})
  }
  async build(lanes){
    const cols=this.cols
    const n=Math.ceil(this.labels.length/8)*8,f=cols.length,nnz=cols.reduce((s,c)=>s+c.length/2,0)
    let bytes=64
    const alloc=size=>{const at=bytes;bytes+=Math.ceil(size/64)*64;return at}
    // Match row() in kernel/index.c, including the short last block.
    const start=new Int32Array(n)
    let packed=0
    for(let i=0;i<n;i++){const left=i&~63;start[i]=packed-left;packed+=n-left}
    if(n*H*8>2147483647||packed<128*H)throw Error('结构索引维度无效')
    const spec={n,f,labels:this.labels,wasm:this.wasm,g:alloc(packed*8),
      offset:alloc((f+1)*4),ids:alloc(nnz*4),val:alloc(nnz*4),scratch:alloc(4096*lanes),h:alloc(n*H*8)}
    const pages=Math.ceil(bytes/65536)
    spec.memory=new WebAssembly.Memory({initial:pages,maximum:pages,shared:lanes>1})
    this.spec=spec
    this.ctx=await attachIndex(spec)
    this.start=start
    return spec
  }
  factor(){
    const {spec,cols,start,ctx}=this,{n,f}=spec
    const buf=spec.memory.buffer,G=new Float64Array(buf,spec.g,(spec.offset-spec.g)/8)
    const nnz=(spec.val-spec.ids)/4
    const offset=new Int32Array(buf,spec.offset,f+1),ids=new Int32Array(buf,spec.ids,nnz),val=new Float32Array(buf,spec.val,nnz)
    let ptr=0
    // Upper triangle of X X^T + .48 I. Padding rows have no support.
    for(let i=0;i<n;i++)G[start[i]+i]=.48
    for(let a=0;a<f;a++){
      offset[a]=ptr
      const col=cols[a]
      for(let i=0;i<col.length;i+=2){
        const r=col[i],v=col[i+1],row=start[r]
        ids[ptr]=r;val[ptr++]=v
        for(let j=i;j<col.length;j+=2)G[row+col[j]]+=v*col[j+1]
      }
    }
    offset[f]=ptr

    this.cols=null
    for(let k=0;k<n;k+=64){
      const error=ctx.ops.factor(spec.g,n,k,Math.min(n,k+64))
      if(error)throw Error('部件索引分解失败 '+error)
    }
  }
  // Consume the view before the next call. It aliases the retired factor.
  project(first,count){
    const s=this.spec
    if(count>128||first+count>s.f||first<0||count<1)throw Error('索引块越界')
    if(this.ctx.ops.emit(s.h,s.n,H,W,s.offset,s.ids,s.val,first,count,s.g,s.scratch))
      throw Error('风格索引越界')
    return new Float32Array(s.memory.buffer,s.g,count*H)
  }
  get byteLength(){return this.spec.f*H*4}
  copy(recycle){
    const out=recycle??new Float32Array(this.spec.f*H)
    for(let i=0;i<this.spec.f;i+=128)out.set(this.project(i,Math.min(128,this.spec.f-i)),i*H)
    return out
  }
  async style(code,run,notify,parallel){
    // Target writes and factorization occupy disjoint regions in memory.
    notify(parallel?'并行提取规划与分解索引':'提取原生字规划')
    const targets=run('teachers',this.labels.length,{code})
    if(!parallel)notify('分解部件索引')
    this.factor()
    await targets
    const h=this.ctx.h, all=this.labels.map((_,i)=>i)
    const centers=new Map()
    this.refs=this.groups.map(ix=>{
      if(ix.length<12)ix=all
      if(centers.has(ix))return centers.get(ix)
      const v=new Float64Array(H)
      for(let col=0;col<H;col+=W){
        for(const r of ix){
          const start=col*this.spec.n+r*W
          for(let j=0;j<W;j++)v[col+j]+=h[start+j]
        }
      }
      const value=Float32Array.from(v,x=>x/ix.length)
      centers.set(ix,value)
      return value
    })
    notify('汇总部件证据')
    await run('solve',H/W,{})

  }
}

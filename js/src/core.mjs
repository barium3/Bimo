// Frozen Bimo, shared read-only weights with isolated per-lane scratch.
// We use the original little-endian F32 safetensors directly, without conversion.
const WEIGHT_BYTES = 52575184, D = 320, LIMIT = 550, MIX = 24
const f = Math.fround
const vector = n => new Float32Array(n)
function plus(a, b) {
  for (let i=0; i<a.length; ++i) a[i] += b[i]
  return a
}
function positions(dim, t, scale) {
  const a = vector(dim)
  for (let j=0; j<dim/2; ++j) {
    const theta = f(t * f(Math.exp(f(f(-Math.log(10000) * (2*j)) / dim))))
    a[j] = f(scale) * f(Math.sin(theta))
    a[j+dim/2] = f(scale) * f(Math.cos(theta))
  }
  return a
}
// Normal CDF via erfc (the GELU in Bimo uses the exact, not tanh, definition).
function gelu(x) {
  for (let i=0; i<x.length; ++i) {
    const a = x[i], z = Math.abs(a) * Math.SQRT1_2, t = 1/(1+0.5*z)
    const erfc = t*Math.exp(-z*z-1.26551223+t*(1.00002368+t*(0.37409196+t*(0.09678418+
      t*(-0.18628806+t*(0.27886807+t*(-1.13520398+t*(1.48851587+t*(-0.82215223+t*0.17087277)))))))))
    x[i] = a*(a<0 ? erfc*0.5 : 1-erfc*0.5)
  }
  return x
}

function attention(q,pairs,n,net){
  const d=q.length,out=net.temp(d),probs=net.probs
  out.fill(0)
  // Each cached entry is packed [K, V]. All heads have width 64.
  if(n===1){out.set(pairs[0].subarray(d));return out}
  for (let h=0; h<d; h+=64) {
    let max = -Infinity, sum = 0
    for (let t=0; t<n; ++t) {
      const kv = pairs[t]
      let score = 0
      for (let j=h; j<h+64; ++j) score += q[j]*kv[j]
      probs[t] = score*0.125
      max = Math.max(max, probs[t])
    }
    for (let t=0; t<n; ++t) sum += probs[t] = Math.exp(probs[t]-max)
    for (let t=0; t<n; ++t) {
      const p = probs[t]/sum, kv = pairs[t]
      for (let j=h; j<h+64; ++j) out[j] += p*kv[d+j]
    }
  }
  return out
}
export function codeVector(style, base) {
  if (style === 'default' || style === undefined) return base
  if (!(Array.isArray(style) || style instanceof Float32Array) || style.length !== 128 ||
      !style.every(v => typeof v === 'number' && Number.isFinite(f(v)))) throw Error('需要 128 个有限风格坐标')
  return new Float32Array(style)
}

export class Engine {
  static async load(progress,lanes,io) {
    const start = performance.now()
    const pages=Math.ceil(WEIGHT_BYTES/65536)+lanes
    const memory = new WebAssembly.Memory({initial:pages,maximum:pages,shared:lanes>1})
    const get = async name => {
      const r = await fetch(new URL(name, import.meta.url), {cache:'no-store'})
      if (!r.ok) throw Error('无法读取 '+name)
      return r
    }
    const [wasm,vocab,style,model]=await Promise.all([
      get(lanes>1?'shared.wasm':'matvec.wasm').then(r=>r.arrayBuffer()),
      io.json('base/vocabulary.json'),io.json('style/default.json'),io.read('base/base.safetensors',progress)
    ])
    if(model.byteLength!==WEIGHT_BYTES||vocab.length!==3961)throw Error('Bimo 资源长度不符')
    new Uint8Array(memory.buffer,0,WEIGHT_BYTES).set(new Uint8Array(model))
    model.transfer?.(0) // No surviving views of the verified transport buffer.
    const engine=await Engine.attach({memory,vocab,style,wasm},0)
    engine.loadMs=performance.now()-start
    return engine
  }
  static async attach(bundle,lane){
    const {memory,vocab,style,wasm}=bundle
    const {instance}=await WebAssembly.instantiate(wasm,{env:{__linear_memory:memory,
      __indirect_function_table:new WebAssembly.Table({element:'anyfunc',initial:1})}})
    const bytes=new Uint8Array(memory.buffer,0,WEIGHT_BYTES)
    // LocalAssets validated the pinned model before copying it to WebAssembly memory.
    const offset = Number(new DataView(memory.buffer).getBigUint64(0,true))+8
    const header = JSON.parse(new TextDecoder().decode(bytes.slice(8,offset)))
    const weights = Object.create(null)
    for (const [name,{dtype,data_offsets:[begin,end],shape}] of Object.entries(header)) {
      if (dtype!=='F32' || offset+end>WEIGHT_BYTES || end-begin!==shape.reduce((n,s)=>n*s,4))
        throw Error('不兼容的张量 '+name)
      weights[name] = new Float32Array(memory.buffer, offset+begin, (end-begin)/4)
    }
    const engine = new Engine()
    const scratch = memory.buffer.byteLength-65536*(lane+1)
    Object.assign(engine, {
      weights, vocab:new Map(vocab.map((c,i)=>[c,i])), base:codeVector(style),
      X:new Float32Array(memory.buffer,scratch,8192), Y:new Float32Array(memory.buffer,scratch+32768,8192),
      mv:instance.exports.matvec, mv4:instance.exports.mat4, positions:Array.from({length:LIMIT+1},(_,i)=>positions(D,i,0.18)),
      bytes:memory.buffer.byteLength,bundle,lane
    })
    return engine
  }
  constructor(){
    this.probs=new Float64Array(LIMIT+1)
    this.arena=null
    this.temps=new Map()
    this.keys=Array.from({length:6},()=>[])
    this.views=new Map()
  }
  // Reserve only temporaries here. KV pairs have independent lifetimes.
  temp(n){
    if(!this.arena)return vector(n)
    let pool=this.temps.get(n)
    if(!pool){pool={used:0,slots:[]};this.temps.set(n,pool)}
    const k=pool.used++
    return pool.slots[k]??=vector(n)
  }
  begin(){
    for(const pool of this.temps.values())pool.used=0
    this.arena=true
  }
  linear(key,x,dst=null){
    const w = this.weights[key+'.weight'], b = this.weights[key+'.bias']
    const n=x.length, m=b ? b.length : w.length/n
    if (w.length!==n*m || n>2048 || m>2048) throw Error('矩阵形状不匹配 '+key)
    if (b && n%16 === 0) {
      this.X.set(x)
      this.mv(w.byteOffset,this.X.byteOffset,b.byteOffset,this.Y.byteOffset,n,m)
      const y=dst||this.temp(m)
      if(!this.views.has(m))this.views.set(m,this.Y.subarray(0,m))
      y.set(this.views.get(m))
      return y
    }
    const y = dst||this.temp(m)
    for (let i=0; i<m; ++i) {
      let sum = 0
      for (let j=0; j<n; ++j) sum += w[i*n+j]*x[j]
      y[i] = sum+(b?.[i]??0)
    }
    return y
  }
  norm(key,x) {
    const w=this.weights[key+'.weight'], b=this.weights[key+'.bias'], y=this.temp(x.length)
    let mean=0, variance=0
    for (let i=0;i<x.length;++i) mean+=x[i]
    mean/=x.length
    for (let i=0;i<x.length;++i) variance+=(x[i]-mean)**2
    const inv=1/Math.sqrt(variance/x.length+1e-5)
    for (let i=0;i<x.length;++i) y[i]=(x[i]-mean)*inv*w[i]+b[i]
    return y
  }
  read(key, h, norm, kv) {
    const q=this.linear(key+'.q',norm)
    return plus(h,this.linear(key+'.out',attention(q,kv,kv.length,this)))
  }
  ff(key,h) {
    return plus(h,this.linear(key+'.ff.3',gelu(this.linear(key+'.ff.1',this.norm(key+'.ff.0',h)))))
  }
  context(code) {
    let h=plus(this.linear('memory.2',gelu(this.linear('memory.0',vector(38)))),this.linear('page_style',code))
    plus(h,positions(192,0,0.12))
    for (let i=0;i<3;++i) {
      const k='stream.'+i, norm=this.norm(k+'.norm',h)
      this.read(k+'.att',h,norm,[this.linear(k+'.att.kv',norm)])
      this.ff(k,h)
    }
    return {delta:this.linear('couple.1',this.norm('couple.0',h)), style:this.linear('glyph_style',code)}
  }
  text(id) {
    const emb=this.weights['text.0.weight'].subarray(id*D,(id+1)*D)
    return this.linear('text.2',this.norm('text.1',emb))
  }
  slotLinear(key,rows){
    const w=this.weights[key+'.weight'],b=this.weights[key+'.bias']
    const n=rows[0].length,m=b.length
    if(rows.length!==12||w.length!==n*m||n%16!==0||Math.max(n,m)>2048)throw Error('规划投影维度错误')
    const out=[]
    for(let base=0;base<12;base+=4){
      for(let i=0;i<4;i++)this.X.set(rows[base+i],n*i)
      this.mv4(w.byteOffset,this.X.byteOffset,b.byteOffset,this.Y.byteOffset,n,m)
      for(let i=0;i<4;i++){
        const y=this.temp(m)
        y.set(this.Y.subarray(i*m,(i+1)*m))
        out.push(y)
      }
    }
    return out
  }
  native(id,style) {
    const w=this.weights,c=plus(this.text(id),style)
    const rows=Array.from({length:12},(_,i)=>{
      const r=this.temp(D)
      r.set(w.slots.subarray(i*D,(i+1)*D))
      return plus(r,c)
    })
    const norms=rows.map(r=>this.norm('plan_block.norm',r))
    const kv=this.slotLinear('plan_block.att.kv',norms)
    const q=this.slotLinear('plan_block.att.q',norms)
    const read=this.slotLinear('plan_block.att.out',q.map(v=>attention(v,kv,12,this)))
    const ff=rows.map((r,i)=>this.norm('plan_block.ff.0',plus(r,read[i])))
    const out=this.slotLinear('plan_block.ff.3',this.slotLinear('plan_block.ff.1',ff).map(gelu))
    return rows.map((r,i)=>this.norm('norm',plus(r,out[i])))
  }
  project(plan) {
    const mean=vector(D)
    for (let j=0;j<D;++j) {
      let s=0
      for (const row of plan) s+=row[j]
      mean[j]=s/12
    }
    const layers=Array.from({length:6},(_,i)=>({
      k:'layers.'+i, kv:[], cross:i%2 ? plan.map(h=>this.linear('layers.'+i+'.read.kv',h)) : null
    }))
    return {mean,layers}
  }
  *trace(plan,delta,state=null) {
    const {mean,layers}=this.project(plan)
    try{
    const x=vector(5), prefix=state?.ink||[], origin=state?.origin||[0,0]
    for (let t=0;t<=LIMIT;++t) {
      this.begin()
      const h=plus(plus(this.linear('motion',x),mean),this.positions[t])
      for (let i=0;i<6;++i) {
        if (i===4) {
          if(state)(state.last??=vector(D)).set(h)
          plus(h,delta)
        }
        const {k,kv,cross}=layers[i], norm=this.norm(k+'.norm',h)
        kv.push(this.linear(k+'.att.kv',norm,this.keys[i][t]??=vector(2*D)))
        this.read(k+'.att',h,norm,kv)
        if (cross) this.read(k+'.read',h,this.norm(k+'.pre',h),cross)
        this.ff(k,h)
      }
      if(t<prefix.length) {
        const p=prefix[t],u=f(f(p[0])-origin[0]),v=f(f(p[1])-origin[1])
        x[2]=(u-x[0])*16; x[3]=(v-x[1])*16
        x[0]=u; x[1]=v; x[4]=p[2]
        yield p.slice()
        continue
      }
      if(state?.fixed)return false
      if (!t) { x[4]=1; yield [...origin,1]; continue }
      const y=this.linear('head.1',this.norm('head.0',h))
      if (!Number.isFinite(y[0])) throw Error('风格幅度过大，计算越界')
      const lift=+(y[1]>y[0])
      if (y[2]>y[lift]) return false
      if (t===LIMIT) return true
      const start=3+5*MIX*lift
      let best=start
      for (let j=start+5;j<start+5*MIX;j+=5) if(y[j]>y[best]) best=j
      const dx=f(y[best+1]*(lift ? .5 : .0625)), dy=f(y[best+2]*(lift ? .5 : .0625))
      x[0]+=dx; x[1]+=dy; x[2]=dx*16; x[3]=dy*16; x[4]=lift
      if (!Number.isFinite(x[0]+x[1])) throw Error('笔迹数值越界')
      yield [f(x[0]+origin[0]),f(x[1]+origin[1]),lift]
    }
    }finally{this.arena=null}
  }
  *page(items,code,prefix,partial){
    const frames=[[],[],[]], totals=[new Float64Array(8)]
    let done=vector(192), origin=vector(2), previous=origin, line=0, begin=0, before=0, lineOrigin=origin
    const style=this.linear('glyph_style',code), pageStyle=this.linear('page_style',code)
    for(let j=0;j<items.length;j++) {
      const item=items[j], src=prefix[j], ink=src?.ink??[]
      if(src) {line=src.row; origin=new Float32Array(ink[0].slice(0,2))}
      if(j&&line!==items[j-1].row) {before=begin;begin=j}
      if(j===begin)lineOrigin=origin
      const mem=vector(38)
      const ranges=[[Math.max(0,j-1),j],[begin,j],[before,begin],[0,j]]
      ranges.forEach(([a,b],i)=>{
        if(b<=a)return
        for(let k=0;k<8;k++) {
          const m=(totals[b][k]-totals[a][k])/(b-a)
          mem[i*9+k]=k<6?Math.asinh(m-origin[k%2]):m
        }
        mem[i*9+8]=Math.log1p(b-a)
      })
      if(j)for(let k=0;k<2;k++)mem[36+k]=Math.asinh(f(origin[k]-previous[k]))
      const next=items[j+1], future=next?.id!=null?plus(this.linear('future',this.text(next.id)),pageStyle):pageStyle
      const z=plus(plus(plus(this.linear('memory.2',gelu(this.linear('memory.0',mem))),future),done),positions(192,j,.12))
      frames.forEach((kv,i)=>{
        const k='stream.'+i,norm=this.norm(k+'.norm',z)
        kv.push(this.linear(k+'.att.kv',norm))
        this.read(k+'.att',z,norm,kv)
        this.ff(k,z)
      })
      const state={ink,origin,fixed:!!src&&!(partial&&j===prefix.length-1)}
      const delta=this.linear('couple.1',this.norm('couple.0',z))
      const it=this.trace(item.plan||this.native(item.id,style),delta,state)
      const points=[]
      let step
      while(!(step=it.next()).done){points.push(step.value);yield {index:j,point:step.value}}
      done=this.linear('completed.1',this.norm('completed.0',state.last))
      const vectors=vector(384);vectors.set(z);vectors.set(done,192)
      const landing=this.linear('place.3',gelu(this.linear('place.1',this.norm('place.0',vectors))))
      if(!landing.every(Number.isFinite))throw Error('行文数值异常')
      const xs=points.map(p=>f(p[0])),ys=points.map(p=>f(p[1]))
      const geo=[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys),xs.at(-1),ys.at(-1),points.length/50,points.reduce((s,p)=>s+p[2],0)/8]
      totals.push(totals[j].map((v,i)=>v+geo[i]))
      item.row=line
      yield {index:j,result:{ink:points,row:line,cap:step.value,given:ink.length}}
      previous=origin
      if(j+1>=prefix.length){
        const br=landing[0]>0
        if(br)line++
        origin=plus((br?lineOrigin:origin).slice(),landing.subarray(br?3:1))
      }
    }
  }
}

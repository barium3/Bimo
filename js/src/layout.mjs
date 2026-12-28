// Geometry never changes model-space coordinates. All operations work offline.
const num=(x,pos=false)=>{
  if(!Number.isFinite(x)||Math.abs(x)>1e12||(pos&&x<=0))throw Error('无效的排版数值')
  return x
}
function box(b){
  if(!Array.isArray(b)||b.length!==4)throw Error('bounds 需要 [x,y,width,height]')
  return b.map((x,i)=>num(x,i>=2))
}
function alignment(a){
  const i=['start','center','end'].indexOf(a)
  if(i<0)throw Error('对齐应为 start、center 或 end')
  return i/2
}
function extent(rows){
  let x=Infinity,y=x,r=-x,b=-x
  for(const g of rows)for(const [u,v] of g.ink){x=Math.min(u,x);y=Math.min(v,y);r=Math.max(u,r);b=Math.max(v,b)}
  return [x,y,r-x,b-y]
}
function project(g,fn){
  const row={...g,space:'layout',ink:g.ink.map(([u,v,s])=>[...fn(u,v),s])}
  if(g.center)row.center=fn(...g.center)
  return row
}
const aliases={fontSize:'font_size',letterSpacing:'letter_spacing',lineSpacing:'line_spacing'}
const defaults={bounds:null,font_size:64,letter_spacing:0,line_spacing:0,direction:'horizontal',wrap:true,padding:0,align:'start',overflow:'shrink'}
export class Layout {
  constructor(spec={}){
    if(!spec||typeof spec!=='object'||Array.isArray(spec))throw Error('无效排版')
    Object.assign(this,defaults)
    for(const [k,v] of Object.entries(spec)){
      const key=aliases[k]||k
      if(!Object.hasOwn(defaults,key))throw Error('未知排版选项 '+k)
      this[key]=v
    }
    if(this.bounds!=null)this.bounds=Object.freeze(box(this.bounds))
    num(this.font_size,true);alignment(this.align)
    if([this.letter_spacing,this.line_spacing,this.padding].some(v=>num(v)<0)||
      (this.bounds&&2*this.padding>=Math.min(...this.bounds.slice(2)))||
      !['horizontal','vertical','vertical-lr'].includes(this.direction)||
      !['error','shrink'].includes(this.overflow)||typeof this.wrap!=='boolean')throw Error('请检查间距、留白或排版方向')
    Object.freeze(this)
  }
  place(rows,flow='g'.repeat(rows.length)){
    if(!rows.length||typeof flow!=='string'||!/^([g \n])+$/.test(flow)||[...flow].filter(x=>x==='g').length!==rows.length)throw Error('排版单元与轨迹数量不匹配')
    const vertical=this.direction!=='horizontal',f=this.font_size,pad=this.padding
    const adv=f+this.letter_spacing,step=f+this.line_spacing
    const limit=this.bounds?this.bounds[vertical?3:2]-2*pad:Infinity
    const lines=[0],cells=[]
    for(const c of flow){
      if(c==='\n'){lines.push(0);continue}
      if(this.wrap&&lines.at(-1)&&lines.at(-1)*adv+f>limit+1e-9)lines.push(0)
      if(c==='g')cells.push([lines.length-1,lines.at(-1)])
      lines[lines.length-1]++
    }
    const lengths=lines.map(n=>Math.max(0,n*adv-this.letter_spacing))
    const run=Math.max(...lengths),cross=(lines.length-1)*step+f
    const [w,h]=vertical?[cross,run]:[run,cross]
    const frame=this.bounds||[0,0,w+2*pad,h+2*pad]
    const [x,y,width,height]=frame
    const factor=Math.min(1,(width-2*pad)/w,(height-2*pad)/h)
    if(factor<1-1e-10&&this.overflow==='error')throw Error('文字超出边界')
    const slack=(vertical?width:height)-2*pad-cross*factor,a=alignment(this.align)
    const glyphs=rows.map((row,i)=>{
      const [line,cell]=cells[i]
      const room=(vertical?height:width)-2*pad-lengths[line]*factor
      const along=(vertical?y:x)+pad+room*a+(cell*adv+f/2)*factor
      const across=this.direction==='vertical'?x+width-pad-(line*step+f/2)*factor-slack*a:(vertical?x:y)+pad+(line*step+f/2)*factor+slack*a
      const cx=vertical?across:along
      const mark=[...row.char].length===1&&'，。；：、！？,.!?:;'.includes(row.char)
      const cy=(vertical?along:across)+(mark&&!vertical?.22*f*factor:0)
      const [left,top,gw,gh]=extent([row]),r=(mark?.35:.88)*f*factor/Math.max(gw,gh,1e-9)
      return {...project(row,(u,v)=>[cx+(u-left-gw/2)*r,cy+(v-top-gh/2)*r]),line,cell,center:[cx,cy]}
    })
    return {glyphs,frame,stroke:f*factor*.022,factor}
  }
}
function transform(page,{op,...opt}){
  let [x,y,w,h]=page.frame,stroke=page.stroke,frame,fn
  if(op==='fit'){
    const {padding=0,align='center'}=opt
    frame=box([opt.x??0,opt.y??0,opt.width,opt.height])
    const [u,v,width,height]=frame
    if(num(padding)<0||2*padding>=Math.min(width,height))throw Error('画布留白超出可用范围')
    const [l,t,gw,gh]=extent(page.glyphs),a=alignment(align)
    const s=Math.min((width-2*padding)/(gw+stroke),(height-2*padding)/(gh+stroke))
    const dx=u+padding+(width-2*padding-(gw+stroke)*s)*a+stroke*s/2
    const dy=v+padding+(height-2*padding-(gh+stroke)*s)*a+stroke*s/2
    fn=(u,v)=>[dx+(u-l)*s,dy+(v-t)*s]
    stroke*=s
  }else if(op==='move'){
    const a=num(opt.x),b=num(opt.y)
    frame=[x+a,y+b,w,h];fn=(u,v)=>[u+a,v+b]
  }else if(op==='scale'||op==='rotate'){
    const f=op==='scale'?num(opt.value,true):1,a=op==='rotate'?num(opt.value)*Math.PI/180:0
    const c=f*Math.cos(a),s=f*Math.sin(a),cx=x+w/2,cy=y+h/2
    fn=(u,v)=>[cx+(u-cx)*c-(v-cy)*s,cy+(u-cx)*s+(v-cy)*c]
    const W=Math.abs(w*c)+Math.abs(h*s),H=Math.abs(w*s)+Math.abs(h*c)
    frame=[cx-W/2,cy-H/2,W,H];stroke*=f
  }else throw Error('不支持的整幅变换')
  if(![...frame,stroke].every(Number.isFinite)||Math.min(stroke,...frame.slice(2))<=0)throw Error('无效的画布或比例')
  return {...page,glyphs:page.glyphs.map(g=>project(g,fn)),frame,stroke}
}
function textFor(rows,flow){
  let i=0
  return [...flow].map(c=>{
    if(c!=='g')return c
    const g=rows[i++]
    return g.query?'['+g.query+']':g.original||g.char
  }).join('')
}
export class Result extends Array {
  static get [Symbol.species](){return Array}
  constructor(rows,style,meta,pen,layout=null,steps=[]){
    super()
    if(!Array.isArray(rows)||!rows.length||rows.length>64||style?.length!==128||!Array.from(style).every(n=>Number.isFinite(n)&&Number.isFinite(Math.fround(n)))||!Array.isArray(steps)||steps.length>64)throw Error('无效的书写记录')
    this.push(...rows)
    this.style=Object.freeze(Array.from(style,Math.fround))
    this.metadata={...meta,flow:meta?.flow??'g'.repeat(rows.length)}
    this.pen=pen;this.spec=layout?new Layout(layout):null;this.steps=structuredClone(steps)
    if(this.spec||steps.length)this.page()
  }
  static from(input,pen){
    const r=typeof input==='string'?JSON.parse(input):input
    if(r?.schema_version!==1||!r.metadata||!Array.isArray(r.glyphs))throw Error('书写记录格式无效')
    let last=0
    for(const [i,g] of r.glyphs.entries()){
      const line=g.row??0
      if(typeof g.char!=='string'||g.space==='layout'||!Array.isArray(g.ink)||g.ink.length>550||g.ink[0]?.[2]!==1||
        g.ink.some(p=>!Array.isArray(p)||p.length!==3||!p.every(n=>Number.isFinite(n)&&Number.isFinite(Math.fround(n)))||![0,1].includes(p[2]))||
        !Number.isInteger(line)||line<last||line>last+(i?1:0)||!Number.isInteger(g.given??0)||(g.given??0)<0||g.given>g.ink.length)throw Error('无效的笔迹或行号')
      last=line
    }
    const flow=r.metadata.flow
    if(flow!=null&&(typeof flow!=='string'||flow.length>32768||/[^g \n]/.test(flow)||flow.split('g').length!==r.glyphs.length+1))throw Error('无效的排版单元')
    return new Result(structuredClone(r.glyphs),r.vector,r.metadata,pen,r.layout,r.transforms)
  }
  get glyphs(){return Array.from(this)}
  get truncated(){return this.some(g=>g.cap)}
  get prefix(){const rows=this.filter(g=>g.given).map(g=>({char:g.char,row:g.row??0,ink:structuredClone(g.ink.slice(0,g.given))}));return rows.length?rows:null}
  get strokes(){return this.map(g=>g.ink.reduce((a,[x,y,start])=>{if(start)a.push([]);a.at(-1).push([x,y]);return a},[]))}
  get completed(){return !this.warnings.some(w=>w.code!=='layout_shrunk')}
  get warnings(){
    const out=[]
    this.forEach((g,i)=>{
      if(g.cap)out.push({code:'point_limit',unit:i+1})
      if(this.metadata.partial&&this.metadata.prefix_units===i+1&&g.given&&!g.ink.slice(g.given).some(([x,y,s],j)=>!s&&(x!==g.ink[g.given+j-1][0]||y!==g.ink[g.given+j-1][1])))out.push({code:'no_new_motion',unit:i+1})
    })
    if(this.metadata.unfinished)out.push({code:'unfinished',unit:this.length})
    if(this.spec){const factor=this.page().factor;if(factor<1-1e-10)out.push({code:'layout_shrunk',factor})}
    return out
  }
  page(){
    let page
    if(this.spec)page=this.spec.place(this,this.metadata.flow)
    else if(!this.every(g=>'row'in g))page=new Layout().place(this)
    else{
      const [x,y,w,h]=extent(this)
      page={glyphs:this.glyphs,frame:[x-.15625,y-.15625,w+.3125,h+.3125],stroke:.0375,factor:1}
    }
    return this.steps.reduce(transform,page)
  }
  get placed(){return structuredClone(this.page().glyphs)}
  get frame(){return Array.from(this.page().frame)}
  get bounds(){return extent(this.page().glyphs)}
  get size(){return this.bounds.slice(2)}
  layout(spec={}){return new Result(structuredClone(this.glyphs),this.style,this.metadata,this.pen,spec)}
  transform(step){return new Result(structuredClone(this.glyphs),this.style,this.metadata,this.pen,this.spec,[...this.steps,step])}
  fit(width,height,options={}){return this.transform({...options,op:'fit',width,height})}
  move(x=0,y=0){return this.transform({op:'move',x,y})}
  rotate(value){return this.transform({op:'rotate',value})}
  scale(value){return this.transform({op:'scale',value})}
  cut(fraction,unit=this.length){
    if(typeof unit==='object')unit=unit.unit??this.length
    if(num(fraction,true)>1||!Number.isInteger(unit)||unit<1||unit>this.length)throw Error('无效的切分位置')
    const rows=structuredClone(this.slice(0,unit)),g=rows.at(-1)
    const n=Math.max(1,Math.floor(g.ink.length*fraction)),partial=n<g.ink.length
    if(partial){g.ink.length=n;g.cap=false;if(g.given)g.given=Math.min(g.given,n)}
    const flow=this.metadata.flow.split('g').slice(0,unit).join('g')+'g'
    const meta={...this.metadata,flow,text:textFor(rows,flow),unfinished:partial||!!(unit===this.length&&this.metadata.unfinished),partial:false,prefix_units:rows.filter(r=>r.given).length}
    return new Result(rows,this.style,meta,this.pen,this.spec,this.steps)
  }
  append(text,options={}){
    if(typeof text!=='string'||!text.trim())throw Error('请输入追加文字')
    const {pen=this.pen,...args}=options
    if(!pen)throw Error('追加需要载入模型')
    return pen.write(textFor(this,this.metadata.flow)+text,{...args,prefix:this})
  }
  toRecord(){
    const record={schema_version:1,metadata:this.metadata,glyphs:this.glyphs,vector:this.style,completed:this.completed,truncated:this.truncated,warnings:this.warnings}
    if(this.spec||this.steps.length)Object.assign(record,{layout:this.spec,transforms:this.steps,frame:this.frame,bounds:this.bounds,stroke_width:this.page().stroke,placed:this.placed})
    return record
  }
  toJSONRecord(){return JSON.stringify(this.toRecord())}
  toSVG({replay=false,color='#24231f'}={}){
    if(!/^#[0-9a-f]{3,8}$/i.test(color))throw Error('请使用十六进制墨色')
    const {glyphs,frame,stroke}=this.page()
    let at=0
    const paths=[]
    for(const row of glyphs){
      let path=''
      const finish=()=>{
        if(!path)return
        const sec=Math.max(.08,(path.match(/L/g)||[]).length/100)
        const anim=replay?'<animate attributeName="stroke-dashoffset" from="1" to="0" begin="'+at+'s" dur="'+sec+'s" fill="freeze"/>':''
        paths.push('<path d="'+path+'"'+(replay?' pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"':'')+'>'+anim+'</path>')
        at+=sec
      }
      for(const [x,y,s] of row.ink){if(s){finish();path=''}path+=(s?'M':'L')+x+' '+y}
      finish()
    }
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+frame.join(' ')+'" fill="none" stroke="'+color+'" stroke-width="'+stroke+'" stroke-linecap="round" stroke-linejoin="round">'+paths.join('')+'</svg>'
  }
  replay(opts={}){return this.toSVG({...opts,replay:true})}
}

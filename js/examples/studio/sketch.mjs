import {Bimo,Layout,Result,tokenize} from '../../src/bimo.mjs'

const $=id=>document.getElementById(id)
const examples=['清风徐来水波不兴','山沐清风钰昕流水','山[沐⿰]水[⿱木木]沐','春江花月夜','明月松间照清泉石上流','笔墨生香','云深不知处','永']
let pen, sketch, page, running=false, animation=false, generation=0
let shown=0, total=0, last=0, dirty=true, color='#24231f', pendingTimer, currentText='', ex=0
let paths=[], saved=null, direction, offset, lastTime
const icons={
  pause:'M8 5v14M16 5v14', play:'M7 4l12 8-12 8Z', replay:'M3 11a9 9 0 1 1 2 7M3 5v6h6'
}
function playback() {
  const key=animation?'pause':shown>=total&&!running?'replay':'play'
  const action={pause:'暂停播放',play:'继续播放',replay:'重播笔迹'}[key]
  $('play').setAttribute('aria-label',action)
  $('play').title=action
  $('play').innerHTML='<svg viewBox="0 0 24 24"><path d="'+icons[key]+'"/></svg>'
  $('play').disabled=!total
}
function fill(el){
  el.style.setProperty('--fill',100*(el.value-el.min)/(el.max-el.min)+'%')
}
function directionFor(seed){
  const v=Array.from({length:128},()=>{
    seed=(Math.imul(1664525,seed)+1013904223)>>>0
    return seed/2147483648-1
  })
  const l=Math.hypot(...v)
  return v.map(x=>x/l)
}
direction=directionFor(314159)
function readStyle() {
  const n=+$('style').value
  $('amount').textContent=n===0?'默认':(n>0?'+':'')+n.toFixed(2)
  fill($('style'))
  return !n?undefined:pen?.defaultStyle.map((x,i)=>Math.fround(x+n*direction[i]))
}
function schedule(){
  clearTimeout(pendingTimer)
  readStyle()
  if(pen) pendingTimer=setTimeout(()=>write(),330)
}
function invalidate(){dirty=true;sketch?.loop()}
let continuous=false,manual=false,manualPoints=[],drawing=false,frame=null
function count(){
  const text=$('text').value.trim()
  try{
    const {tokens}=tokenize(text,{layout:true,mapPunctuation:true})
    $('count').textContent=tokens.length+' / 64'
    $('error').textContent=''
  }catch(e){$('count').textContent='– / 64';$('error').textContent=e.message}
  return text
}
function spec(){
  const value=k=>+$(k).value
  const f=value('fontSize'),spacing=value('spacing'),leading=value('leading'),padding=value('padding')
  const vertical=$('layout').value.startsWith('vertical'),wrap=$('wrap').checked
  const n=page.n
  const cols=n<=4?n:n<=6?3:n<=8?4:Math.min(12,Math.ceil(Math.sqrt(n*1.8)))
  const count=wrap?(vertical?Math.ceil(n/cols):cols):n
  let width=value('bw'),height=value('bh')
  const run=count*f+(count-1)*spacing+2*padding
  if(!width&&!height&&!page.flow.includes('\n')){
    const cross=(Math.ceil(n/count)-1)*(f+leading)+f+2*padding
    width=vertical?cross:run;height=vertical?run:cross
  }else if(width||height){
    const d=n*(f+leading)+2*padding
    width||=vertical?d:run
    height||=vertical?run:d
  }
  return new Layout({direction:vertical?$('layout').value:'horizontal',bounds:width&&height?[0,0,width,height]:null,fontSize:f,letterSpacing:spacing,lineSpacing:leading,padding,wrap,align:$('align').value})
}
function view(){
  if(!saved)return
  return $('layout').value==='natural'?new Result(saved.glyphs,saved.style,saved.metadata,pen):saved.layout(spec())
}
function reflow(){
  if(!page)return
  const natural=$('layout').value==='natural'&&saved?.metadata.continuous
  const placeholder=page.tokens.map(t=>({char:t.char||'字',ink:[[0,0,1],[1,1,0]]}))
  const layout=spec()
  const geom=natural?view().page():layout.place(placeholder,page.flow)
  const [x,y,w,h]=geom.frame
  const centers=geom.glyphs.map((g,i)=>{
    const r=page.raw[i]
    return natural?[r.cx,r.cy,r.span]:[...g.center,layout.font_size*geom.factor*('，。；：、！？,.!?:;'.includes(g.char)?.35:.88)]
  })
  frame={natural,x,y,w,h,centers,cell:layout.font_size*geom.factor}
  $('size').textContent=w.toFixed(1)+' × '+h.toFixed(1)
  invalidate()
}
function addGlyph(ink){
  const strokes=[]
  let x0=Infinity,y0=Infinity,x1=-Infinity,y1=-Infinity
  for(const [x,y,start] of ink) {
    if(start||!strokes.length) strokes.push([])
    strokes.at(-1).push([x,y])
    x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y)
  }
  // One glyph of buffering makes it possible to center each letter without the page shifting.
  const cx=(x0+x1)/2,cy=(y0+y1)/2,span=Math.max(1e-9,x1-x0,y1-y0),scale=1/span
  page.raw.push({cx,cy,span})
  for(const stroke of strokes){
    const points=stroke.map(([x,y])=>[(x-cx)*scale,(y-cy)*scale])
    const start=total
    const marks=[]
    for(let i=0;i<points.length-1;i++){
      const a=points[Math.max(i-1,0)],b=points[i],c=points[i+1],d=points[Math.min(i+2,points.length-1)]
      const dist=Math.hypot(c[0]-b[0],c[1]-b[1])
      const steps=Math.ceil(dist*110)+1
      for(let j=0;j<steps;j++){
        const t=j/steps
        const at=k=>b[k]+.5*t*(c[k]-a[k]+t*(2*a[k]-5*b[k]+4*c[k]-d[k]+t*(3*(b[k]-c[k])+d[k]-a[k])))
        const width=.96+Math.min(.25,(c[1]-b[1])*1.7)-Math.min(.32,dist*.92)
        marks.push([at(0),at(1),total,width])
        total+=Math.max(.009,dist)/steps
      }
    }
    marks.push([...points.at(-1),total,.88])
    paths.push({index:page.ready,start,end:total,marks})
    total+=.18
  }
  page.ready++
  playback()
  invalidate()
}
function info(){
  $('summary').textContent=page.ready+' 字　'+page.strokes+' 笔　'+page.points+' 点'
}
async function write(prefix=null){
  clearTimeout(pendingTimer)
  if(!pen)return
  const text=count()
  if($('error').textContent)return
  stopManual()
  const {tokens,flow}=tokenize(text,{layout:true,mapPunctuation:true})
  const id=++generation
  currentText=text;offset=readStyle()
  saved=null;frame=null;paths=[];shown=total=0
  page={tokens,flow,n:tokens.length,ready:0,points:0,strokes:0,raw:[]}
  running=animation=true;busyCache(true)
  $('state').textContent='正在本机推理'
  for(const k of ['json','png','svg','timeline','continue'])$(k).disabled=true
  $('route').textContent='正在生成笔迹'
  $('timing').textContent='本机计算中'
  $('loading').hidden=true
  last=performance.now()
  playback();invalidate()
  let index=0, buffer=[], second
  const start=performance.now()
  try {
    reflow()
    const rows=await pen.write(text,{style:offset??'default',continuous,prefix,mapPunctuation:true,layout:{},
      onStage:msg=>{if(id===generation)$('route').textContent=msg},
      onPoint:(point,i)=>{
        if(id!==generation)return
        if(i!==index){addGlyph(buffer);index=i;buffer=[]}
        buffer.push(point)
        page.points++
        page.strokes+=point[2]
        if(page.points===2)second=performance.now()-start
        info()
      }})
    if(id!==generation)return
    lastTime=performance.now()-start
    addGlyph(buffer);saved=rows;reflow()
    const via=[['native','原生'],['structure','结构'],['compose','组合']].map(([key,l])=>{
      const n=rows.filter(g=>g.via===key).length
      return n?l+' '+n:''
    }).filter(Boolean)
    const given=rows.reduce((s,g)=>s+(g.given||0),0)
    if(given)via.push('保留 '+given+' 点')
    $('route').textContent=via.join('　')
    $('timing').textContent='推理 '+Math.round(lastTime)+' ms'+(pen.stats.rebuilt?'　含索引构建':pen.stats.indexSource==='bundle'?'　含预建索引载入':second&&!given?'　第二点 '+Math.round(second)+' ms':'')
    $('timing').title='从发出请求到整段结果返回，不含播放。'
    $('state').textContent='本机推理就绪'
    $('unit').max=rows.length
    if(+$('unit').value>rows.length)$('unit').value=rows.length
    for(const k of ['json','png','svg','timeline','continue'])$(k).disabled=false
    if(rows.truncated)$('error').textContent='有字达到 550 点上限，笔迹可能不完整。'
    if(rows.warnings.some(x=>x.code==='no_new_motion'))$('error').textContent='模型没有续出新笔迹，请缩短前缀。'
  } catch(e){
    if(id!==generation||e.name==='AbortError')return
    $('state').textContent='本机推理就绪'
    $('error').textContent=e.message
    $('route').textContent='等待输入'
    $('timing').textContent=''
    animation=false
  } finally {
    if(id===generation){running=false;busyCache(false);info();playback();invalidate()}
  }
}
function paint(p){
  const w=p.width,h=p.height,ctx=p.drawingContext
  p.background('#fffdf6')
  if(manual){paintHand(ctx,w,h);return}
  if(!page||!frame)return
  const mobile=w<530, {x,y,w:fw,h:fh,cell:em,centers,natural}=frame
  const factor=Math.min((w-(mobile?28:76))/fw,(h-(mobile?38:78))/fh)
  const left=(w-fw*factor)/2-x*factor,top=(h-fh*factor)/2-y*factor
  const cell=em*factor
  if($('grid').checked&&!natural){
    ctx.save()
    ctx.lineWidth=.85
    for(const [i,[cx,cy]]of centers.entries()){
      const u=left+cx*factor,v=top+cy*factor-('，。；：、！？,.!?:;'.includes(page.tokens[i].char)&&$('layout').value==='horizontal'?.22*cell:0)
      ctx.setLineDash([])
      ctx.strokeStyle='rgba(175,99,65,.19)'
      ctx.strokeRect(u-cell/2,v-cell/2,cell,cell)
      ctx.setLineDash([3.5,4.5]);ctx.beginPath()
      ctx.moveTo(u-cell/2,v);ctx.lineTo(u+cell/2,v)
      ctx.moveTo(u,v-cell/2);ctx.lineTo(u,v+cell/2)
      ctx.stroke()
    }
    ctx.restore()
  }
  if(shown<=0)return
  const thickness=+$('width').value
  ctx.fillStyle=ctx.strokeStyle=color
  ctx.lineCap='round'
  for (const path of paths) {
    if(path.start>shown) break
    const [cx,cy,scale]=centers[path.index],ox=left+factor*cx,oy=top+factor*cy
    const penWidth=natural?.027*factor:cell*.021
    let x0,y0
    for (const [x,y,t,r] of path.marks) {
      if(t>shown)break
      const ax=ox+x*scale*factor,ay=oy+y*scale*factor
      const tip=Math.min(1,.56+(t-path.start)*7,.22+(path.end-t)*8)
      const size=Math.max(.65,penWidth*thickness*r*(path.marks.length===1?1:tip))
      ctx.beginPath()
      if(x0===undefined){ctx.arc(ax,ay,size/2,0,2*Math.PI);ctx.fill()}
      else {ctx.lineWidth=size;ctx.moveTo(x0,y0);ctx.lineTo(ax,ay);ctx.stroke()}
      x0=ax;y0=ay
    }
  }
}
const canvasReady=new Promise(resolve=>{
  new p5(p=>{
    p.setup=()=>{
      sketch=p
      const host=$('canvas')
      p.pixelDensity(Math.min(2,devicePixelRatio||1))
      p.createCanvas(host.clientWidth,host.clientHeight).parent(host)
      new ResizeObserver(()=>{
        if(p.width!==host.clientWidth||p.height!==host.clientHeight){
          p.resizeCanvas(host.clientWidth,host.clientHeight)
          invalidate()
        }
      }).observe(host)
      resolve()
    }
    p.draw=()=>{
      const now=performance.now()
      if(animation) {
        shown=Math.min(total,shown+Math.min(60,now-last)*.008*Number($('speed').value))
        if(!running && shown>=total){ animation=false;playback() }
      }
      last=now
      if(animation || dirty || shown===total) {
        paint(p)
        const pct=total?shown/total*(running?page.ready/page.n:1):0
        $('timeline').value=Math.round(1000*pct)
        $('pct').textContent=Math.round(pct*100)+'%'
        fill($('timeline'))
      }
      dirty=false
      if(!animation)p.noLoop()
    }
  },$('canvas'))
})
$('compose').onsubmit=e=>{e.preventDefault();write()}
$('text').oninput=count
$('text').onkeydown=e=>{
  if(e.key==='Enter'&&!e.isComposing&&!e.shiftKey){e.preventDefault();write()}
}
$('example').onclick=()=>{$('text').value=examples[++ex%examples.length];count();write()}
$('style').oninput=schedule
$('reset').onclick=()=>{$('style').value=0;schedule()}
$('direction').onclick=()=>{
  direction=directionFor(crypto.getRandomValues(new Uint32Array(1))[0])
  if(+$('style').value===0)$('style').value=3
  schedule()
}
$('width').oninput=()=>{
  $('widthVal').textContent=(+$('width').value).toFixed(1)+'×'
  fill($('width'));invalidate()
}
$('grid').onchange=invalidate
for(const el of $('colors').children) el.onclick=()=>{
  color=el.value
  for(const other of $('colors').children) other.setAttribute('aria-pressed',other===el)
  invalidate()
}
$('play').onclick=()=>{
  if(shown>=total&&!running)shown=0
  animation=!animation;last=performance.now();playback();invalidate()
}
$('timeline').oninput=()=>{
  animation=false;shown=total*Number($('timeline').value)/1000
  playback();invalidate()
}
$('png').onclick=()=>{paint(sketch);sketch.saveCanvas('Bimo','png')}
function download(body,type,filename){
  const href=URL.createObjectURL(new Blob([body],{type}))
  const a=document.createElement('a')
  a.href=href;a.download=filename;a.click()
  setTimeout(()=>URL.revokeObjectURL(href),1000)
}
$('json').onclick=()=>{if(saved)download(view().toJSONRecord(),'application/json','Bimo-ink.json')}
$('svg').onclick=()=>{if(saved)download(view().toSVG({color}),'image/svg+xml','Bimo.svg')}
function setMode(enabled){
  continuous=enabled
  $('single').setAttribute('aria-pressed',!enabled)
  $('continuous').setAttribute('aria-pressed',enabled)
  $('natural').disabled=!enabled
  $('layout').value=enabled?'natural':'horizontal'
}
$('single').onclick=()=>{setMode(false);write()}
$('continuous').onclick=()=>{setMode(true);write()}
for(const b of $('samples').children)b.onclick=()=>{$('text').value=b.textContent;write()}
for(const b of $('tabs').children)b.onclick=()=>{
  for(const a of $('tabs').children){
    a.setAttribute('aria-pressed',a===b)
    $(a.dataset.tab).hidden=a!==b
  }
  if(b.dataset.tab!=='resume'&&manual){stopManual();write()}
}
function changeLayout(){
  try {
    if($('layout').value!=='natural')spec()
    reflow()
    $('error').textContent=saved?.truncated?'有字达到 550 点上限，笔迹可能不完整。':''
    $('svg').disabled=$('json').disabled=!saved
  }catch(e){$('error').textContent=e.message;$('svg').disabled=$('json').disabled=true}
}
for(const el of $('arrange').querySelectorAll('select,input'))el.onchange=changeLayout
$('resetPage').onclick=()=>{
  for(const k of ['fontSize','padding','spacing','leading','bw','bh'])$(k).value=$(k).defaultValue
  $('align').value='center';$('layout').value=continuous?'natural':'horizontal';$('wrap').checked=true
  changeLayout()
}
$('cut').oninput=()=>{fill($('cut'));$('fraction').textContent=$('cut').value+'%'}
fill($('cut'))
$('continue').onclick=()=>{
  try{
    if(!saved)throw Error('请先写出一组字')
    write(saved.cut(+$('cut').value/100,+$('unit').value))
  }catch(e){$('error').textContent=e.message}
}
function stopManual(){
  manual=drawing=false
  $('canvas').classList.remove('hand')
  $('hand').textContent='自己起笔'
  $('finish').disabled=true
}
function paintHand(ctx,w,h){
  const unit=Math.min(w,h)*.78
  ctx.strokeStyle='#e7cfbb';ctx.lineWidth=1
  ctx.strokeRect((w-unit)/2,(h-unit)/2,unit,unit)
  ctx.beginPath();ctx.strokeStyle=color;ctx.lineCap='round';ctx.lineJoin='round';ctx.lineWidth=unit*.023
  for(const [x,y,start]of manualPoints){
    const a=w/2+x*unit,b=h/2+y*unit
    if(start)ctx.moveTo(a,b)
    ctx.lineTo(a,b)
  }
  ctx.stroke()
}
$('hand').onclick=()=>{
  if(!pen)return
  const text=count()
  if($('error').textContent||tokenize(text,{layout:true}).tokens.length!==1){$('error').textContent='请先在书写内容中输入一个目标字，再自己起笔。';return}
  clearTimeout(pendingTimer);generation++;pen.cancel()
  busyCache(false);saved=null;manual=true;drawing=animation=running=false;manualPoints=[]
  $('canvas').classList.add('hand')
  if(innerWidth<881)$('paper').scrollIntoView({block:'center',behavior:'instant'})
  $('hand').textContent='清空重写'
  $('route').textContent='请在方框内写几笔'
  $('summary').textContent='手写前缀';$('timing').textContent=text
  for(const k of ['finish','continue','timeline','play','json','png','svg'])$(k).disabled=true
  $('state').textContent='等待起笔'
  invalidate()
}
function sample(e,start){
  const r=$('canvas').getBoundingClientRect(),scale=Math.min(r.width,r.height)*.78
  const x=(e.clientX-r.left-r.width/2)/scale,y=(e.clientY-r.top-r.height/2)/scale
  if(manualPoints.length>=500)return
  if(start)manualPoints.push([x,y,1])
  else {
    const [u,v]=manualPoints.at(-1),d=Math.hypot(x-u,y-v)
    if(d<.022)return
    const n=Math.max(1,Math.round(d/.065))
    for(let i=1;i<=n&&manualPoints.length<500;i++)manualPoints.push([u+(x-u)*i/n,v+(y-v)*i/n,0])
  }
  $('finish').disabled=manualPoints.length<2
  $('summary').textContent='手写前缀　'+manualPoints.length+' 点'
  invalidate()
}
$('canvas').onpointerdown=e=>{
  if(!manual||!e.isPrimary)return
  drawing=true
  $('canvas').setPointerCapture(e.pointerId)
  sample(e,true)
}
$('canvas').onpointermove=e=>{if(manual&&drawing&&e.isPrimary)sample(e,false)}
$('canvas').onpointerup=$('canvas').onpointercancel=()=>{drawing=false}
$('finish').onclick=()=>{
  if(!manual||manualPoints.length<2)return
  if($('text').value.trim()!==$('timing').textContent){$('error').textContent='目标字已更改，请重新起笔。';return}
  const [u,v]=manualPoints[0]
  write(manualPoints.map(([x,y,s])=>[x-u,y-v,s]))
}
const shellReady=Promise.race([(async()=>{
  if(!navigator.serviceWorker)return false
  try{
    await navigator.serviceWorker.register('/app-worker.js',{scope:'/',updateViaCache:'none'})
    await navigator.serviceWorker.ready
    return true
  }catch{return !!navigator.serviceWorker.controller}
})(),new Promise(resolve=>setTimeout(()=>resolve(!!navigator.serviceWorker?.controller),5000))])
let preparing=false,cleared=false
const mib=n=>(n/1048576).toFixed(1)+' MiB'
function busyCache(value){
  $('cache').disabled=value
  if($('storage').open&&!value)storageInfo()
}
async function storageInfo(){
  const state=await Bimo.cacheInfo()
  const stats=pen?.stats,load=pen?.info.cache
  $('shell').textContent=await shellReady?'已保存':'未启用'
  $('files').textContent=state.available?state.assets+' / 7　'+mib(state.assetBytes):'存储不可用'
  $('index').textContent=state.defaultReady?'已保存'+(state.customReady?'':'　'+mib(state.indexBytes)):'未保存'
  $('hits').textContent=load?'命中 '+load.hits+'　读取 '+load.network:cleared?'已清除':'未载入'
  $('resident').textContent=stats?.indexBytes?mib(stats.indexBytes)+(stats.persisted?'　按需读取':'　内存模式'):'尚未使用'
  $('prepare').disabled=preparing||running||(!cleared&&(!pen||!state.available||state.defaultReady))
  $('prepare').textContent=cleared?'重新载入':state.defaultReady?'已建默认索引':'预建默认索引'
  $('clear').disabled=preparing||running||!state.available||!(state.assets||state.indexBytes)
}
$('cache').onclick=()=>{
  $('notice').textContent=cleared?'重新载入需要启动本机服务。':pen?.stats?.cache.warnings.join(' ')||''
  $('storage').showModal()
  storageInfo()
}
$('prepare').onclick=async()=>{
  if(cleared){location.reload();return}
  if(!pen||preparing||running)return
  clearTimeout(pendingTimer)
  preparing=true
  $('prepare').disabled=$('clear').disabled=true
  try{
    const stats=await pen.prepare({style:'default',onStage:s=>{$('notice').textContent=s+'…'}})
    $('notice').textContent=stats.indexSource==='bundle'?'默认索引已校验并保存，可离线使用。':stats.persisted?'索引已保存，下次组字将按需读取。':'索引仅在内存中可用，请检查浏览器存储空间。'
  }catch(e){$('notice').textContent=e.message}
  finally{preparing=false;storageInfo()}
}
$('clear').onclick=async()=>{
  if(preparing||running||!confirm('清除当前版本的模型和结构索引？下次使用需从本机服务重新载入。'))return
  clearTimeout(pendingTimer)
  $('prepare').disabled=$('clear').disabled=true
  try{
    await Bimo.clearCache()
    pen?.close();pen=null;cleared=true
    $('write').disabled=true
    $('state').textContent='缓存已清除'
    $('notice').textContent='已清除模型和索引。重新载入需要启动本机服务。'
  }catch(e){$('notice').textContent=e.message}
  finally{storageInfo()}
}
playback();count();readStyle();fill($('width'))
try{
  await Promise.all([canvasReady,shellReady])
  const touch=matchMedia('(pointer: coarse)').matches
  pen=await Bimo.load({workers:touch?3:6,indexMiB:touch?4:16,
    indexURL:document.querySelector('meta[name="bimo-index"]')?.content,onProgress:p=>{$('loading').textContent='正在载入本地权重　'+p+'%'}})
  $('lanes').textContent='WASM × '+pen.info.workers
  $('loading').hidden=true
  $('write').disabled=false
  write()
} catch(e) {
  $('state').textContent='加载失败'
  $('loading').textContent=e.message+' · 请通过本机启动器打开'
}

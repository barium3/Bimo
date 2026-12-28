import {Bimo} from '../../src/bimo.mjs'

const form=document.querySelector('form')
const status=document.querySelector('p')
new p5(p=>{
  let rows=[],pen
  p.setup=async()=>{
    p.pixelDensity(Math.min(2,devicePixelRatio||1))
    p.createCanvas(840,360)
    p.noLoop()
    try{
      const touch=matchMedia('(pointer: coarse)').matches
      pen=await Bimo.load({workers:touch?3:6,indexMiB:touch?4:16,
        indexURL:document.querySelector('meta[name="bimo-index"]')?.content,assets:'/assets/'})
      form.querySelector('button').disabled=false
      form.requestSubmit()
    }catch(e){status.textContent=e.message}
  }
  form.onsubmit=async e=>{
    e.preventDefault()
    status.textContent='正在书写…'
    try{
      const result=await pen.write(form.querySelector('input').value,{
        onStage:msg=>{status.textContent=msg}
      })
      rows=result.fit(p.width,p.height,{padding:32}).placed
      status.textContent=rows.length+' 字　'+Math.round(pen.stats.elapsed)+' ms'
      p.redraw()
    }catch(e){if(e.name!=='AbortError')status.textContent=e.message}
  }
  p.draw=()=>{
    p.background('#fffdf6')
    p.stroke('#25241e');p.strokeWeight(3.6)
    for(const glyph of rows){
      let prev
      for(const [x,y,start] of glyph.ink){
        if(!start&&prev)p.line(...prev,x,y)
        prev=[x,y]
      }
    }
  }
},'paper')

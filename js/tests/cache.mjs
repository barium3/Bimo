import {session,wait,shell,rss} from './driver.mjs'
import {mkdtempSync,rmSync,writeFileSync} from 'node:fs'
import {join} from 'node:path'
import {tmpdir} from 'node:os'
import assert from 'node:assert/strict'
const profile=mkdtempSync(join(tmpdir(),'bimo-restart-'))
let origin,reference
const src=process.argv[2], report={installed:!!src}
const load=mode=>`(async()=>{
  const start=performance.now()
  window.sdk=await import('./src/bimo.mjs')
  window.pen=await sdk.Bimo.load({cache:'${mode}'})
  return {...pen.info,wall:performance.now()-start}
})()`
const write=text=>`(async()=>{
  const result=await pen.write(${JSON.stringify(text)})
  return {ink:result.map(g=>g.ink),via:result.map(g=>g.via),stats:pen.stats}
})()`
async function renderer({ev,renderers}){
  const p=await renderers()
  await ev('(()=>{const t=performance.now();while(performance.now()-t<115){};return true})()')
  const delta=r=>r.cpuTime-(p.find(q=>q.id===r.id)?.cpuTime||0)
  return (await renderers()).sort((a,b)=>delta(b)-delta(a))[0].id
}
async function measure(ctx,warm){
  const {ev,url,until,version,urls}=ctx
  if(!warm){origin=url;await shell(ev,until)}
  else assert(await ev('!!navigator.serviceWorker.controller'))
  const pid=await renderer(ctx), mem={empty:rss(pid)}
  const info=await ev(load(warm?'offline':'auto'))
  mem.loaded=rss(pid)
  assert.equal(info.cache.hits,warm?7:0)
  assert.equal(info.cache.network,warm?0:7)
  const samples=[]
  const sample=setInterval(()=>samples.push(rss(pid)),100)
  let first
  try{first=await ev(write('沐'))}finally{clearInterval(sample)}
  mem.first=rss(pid)
  mem.sampleMax=Math.max(mem.loaded,mem.first,...samples)
  assert.equal(first.stats.indexSource,warm?'indexeddb':'built')
  if(!warm)assert.equal(first.stats.buildMode,'worker')
  assert(first.stats.persisted&&first.stats.indexBytes<5*1048576)
  const again=await ev(write('⿰氵木'))
  assert.deepEqual(again.ink,first.ink)
  assert.equal(again.stats.pageReads,first.stats.pageReads)
  assert.equal(again.stats.pageHits,first.stats.pageReads)
  if(!warm)reference=first.ink
  else assert.deepEqual(reference,first.ink)
  const mix=await ev(write('山[沐⿰]水钰昕沐'))
  assert.deepEqual(mix.via.slice(0,3),['native','compose','native'])
  assert(mix.ink.every(ink=>ink.length>1))
  const resumed=await ev(`(async()=>{
    const line=await pen.write('山[沐⿰]水',{continuous:true})
    const prefix=line.cut(.5,2)
    const result=await pen.write('山[沐⿰]水',{prefix})
    return {same:JSON.stringify(result[0].ink)===JSON.stringify(line[0].ink),
      count:result.length,svg:result.toSVG().includes('<path'),given:result[1].given}
  })()`)
  assert(resumed.same&&resumed.count===3&&resumed.svg&&resumed.given>0)
  const stress=await ev(`(async()=>{
    await pen.write(pen.structural.slice(0,64).join(''))
    return pen.stats
  })()`)
  assert(stress.indexBytes<16.25*1048576)
  const disk=await ev('sdk.Bimo.cacheInfo()')
  assert(disk.defaultReady&&disk.assets===7&&!disk.customReady)
  await wait(500)
  mem.after=rss(pid)
  assert(!urls.some(u=>/^https?:/.test(u)&&!u.startsWith(url)))
  report[warm?'warm':'cold']={version,info,mem,disk,first:first.stats,again:again.stats,mix:mix.stats,stress}
  console.log({warm,mem,boot:info.wall,first:first.stats.elapsed,second:again.stats.elapsed,disk})
  await ev('pen.close()')
}
try{
  await session('bench.html',ctx=>measure(ctx,false),{src,profile})
  await session('bench.html',ctx=>measure(ctx,true),{profile,offline:origin})
  report.match=true
  writeFileSync('results/cache.json',JSON.stringify(report,null,2))
}finally{rmSync(profile,{recursive:true,force:true,maxRetries:3,retryDelay:100})}

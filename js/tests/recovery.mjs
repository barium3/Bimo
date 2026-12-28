import {session,shell} from './driver.mjs'
import {writeFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const report={}
await session('bench.html',async({ev,until})=>{
  await shell(ev,until)
  const run=js=>ev('(async()=>{'+js+'})()')
  const info=()=>ev('Bimo.cacheInfo()')
  await run(`window.Bimo=(await import('./src/bimo.mjs')).Bimo
    const {openDB,getMany,putMany}=await import('./src/cache.mjs')
    window.db=await openDB()
    window.read=async(s,k)=>(await getMany(db,s,[k]))[0]
    window.set=(s,k,v)=>putMany(db,s,[[k,v]])
    window.fail=async opt=>{try{const p=await Bimo.load(opt);p.close();return 'unexpected success'}catch(e){return e.message}}
    window.load=async(opt={})=>{window.pen?.close();window.pen=await Bimo.load(opt);return pen.info.cache}
    window.write=async(style)=>{const r=await pen.write('沐',{style});return {ink:r[0].ink,stats:pen.stats}}
  `)
  assert.match(await ev("fail({cache:'offline'})"),/离线资源缺失/)
  assert.match(await ev("fail({assets:'https://different.invalid/'})"),/同源/)
  assert.match(await ev("fail({indexMiB:0})"),/indexMiB/)
  assert.match(await ev("fail({cache:'bad'})"),/缓存参数/)
  assert.match(await ev("fail({workers:9})"),/workers/)
  report.initial=await ev('load({indexMiB:1})')
  assert.equal(report.initial.stored,7)
  assert.equal((await info()).indexBytes,0)
  const pair=await run(`const other=await Bimo.load({cache:'offline'})
    try{return await Promise.all([pen.prepare(),other.prepare()])}finally{other.close()}`)
  report.concurrent=pair.map(s=>s.indexSource).sort()
  assert.deepEqual(report.concurrent,['built','indexeddb'])
  const ref=await ev('write()')
  assert(ref.stats.indexBytes<1.25*1048576)
  report.oneMiB=ref.stats
  // Flip a bit without changing the record length. An offline writer must reconstruct it.
  await run(`pen.close()
    const manifest=await read('default','manifest')
    const n=Math.floor(manifest.keys.indexOf('global')/4)
    const a=await read('default',n)
    new Uint8Array(a.buffer)[7]^=128
    await set('default',n,a)
    await load({cache:'offline'})`)
  const fixed=await ev('write()')
  assert.deepEqual(fixed.ink,ref.ink)
  assert(fixed.stats.rebuilt&&fixed.stats.persisted&&fixed.stats.cache.network===0)
  report.rebuilt=fixed.stats
  await run(`pen.close()
    const a=await read('assets','style/default.json')
    new Uint8Array(a)[4]^=128
    await set('assets','style/default.json',a)`)
  report.offlineError=await ev("fail({cache:'offline'})")
  assert.match(report.offlineError,/style\/default.json/)
  report.repaired=await ev('load()')
  assert.equal(report.repaired.hits,6)
  assert.equal(report.repaired.network,1)
  const c=await ev('write(pen.explore({seed:123}))')
  assert(!c.stats.persisted&&!(await info()).customReady)
  assert.notDeepEqual(c.ink,ref.ink)
  report.privateBytes=c.stats.indexBytes
  await ev('load({cacheStyles:true})')
  const opt=await ev('write(pen.explore({seed:123}))')
  assert.deepEqual(opt.ink,c.ink)
  assert(opt.stats.persisted&&(await info()).customReady)
  await ev('load({cacheStyles:true,cache:"offline"})')
  const hit=await ev('write(pen.explore({seed:123}))')
  assert.deepEqual(hit.ink,c.ink)
  assert.equal(hit.stats.indexSource,'indexeddb')
  const back=await ev('write()')
  assert.deepEqual(back.ink,ref.ink)
  assert.equal(back.stats.indexSource,'indexeddb')
  report.custom='opt-in only, restored, isolated'
  await ev('pen.close();Bimo.clearCache({scope:"custom"})')
  const single=await info()
  assert(!single.customReady&&single.defaultReady&&single.assets===7)
  await ev('Bimo.clearCache({scope:"index"})')
  assert(!(await info()).defaultReady&&(await info()).assets===7)
  report.refresh=await ev('load({cache:"refresh"})')
  assert.equal(report.refresh.network,7)
  assert.equal(report.refresh.hits,0)
  await ev('pen.close();Bimo.clearCache()')
  assert.equal((await info()).assets,0)
  report.off=await ev('load({cache:"off"})')
  const off=await ev('write()')
  assert.deepEqual(off.ink,ref.ink)
  assert(!off.stats.persisted)
  assert.equal((await info()).assets,0)
  assert.equal((await info()).indexBytes,0)
  await ev('pen.close();db.close()')
  console.log('cache recovery, concurrent builds, custom styles, refresh, off and clearing passed')
})
await session('bench.html',async({ev,tab,url})=>{
  await tab('Storage.overrideQuotaForOrigin',{origin:new URL(url).origin,quotaSize:1024})
  const state=await ev(`(async()=>{
    const {Bimo}=await import('./src/bimo.mjs')
    const pen=await Bimo.load()
    const result=await pen.write('沐')
    const stats=pen.stats
    pen.close()
    return {stats,n:result[0].ink.length,info:await Bimo.cacheInfo()}
  })()`)
  assert.equal(state.n,48)
  assert(state.stats.cache.warnings.length>0&&!state.stats.persisted&&!state.info.defaultReady)
  report.quota=state
  console.log('quota fallback',state.stats.cache)
},{solo:true})
writeFileSync('results/recovery.json',JSON.stringify(report,null,2))

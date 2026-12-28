import test from 'node:test'
import {join} from 'node:path'
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {Bimo,Layout,Result,tokenize,VERSION,REVISION} from '@barium3/bimo'
import {FILES} from '../src/pins.mjs'
import {LocalAssets} from '../src/cache.mjs'
const read=p=>readFileSync(new URL(p,import.meta.url))
const row={char:'山',ink:[[0,0,1],[1,1,0],[.6,.5,1]],via:'native',style:'default',cap:false}
const r=new Result([row],new Float32Array(128))
test('package version and file inventory',()=>{
  const pkg=JSON.parse(read('../package.json'))
  assert.equal(VERSION,pkg.version)
  assert.deepEqual(Object.keys(pkg.bin).sort(),['bimo-copy','bimo-index'])
  assert(pkg.files.every(path=>/^(src|kernel|bin)\/|^(LICENSE|README(?:\.zh-CN)?\.md)$/.test(path)))
  assert.equal(REVISION.length,24)
  assert.equal(Object.keys(FILES).length,7)
})
const assets=process.env.BIMO_TEST_ASSETS||process.env.BIMO_HOME
test('all seven private files match the SDK', {skip: !assets},()=>{
  for(const [k,[n,h]] of Object.entries(FILES)){
    const b=readFileSync(join(assets,k))
    assert.equal(b.length,n)
    assert.equal(createHash('sha256').update(b).digest('hex'),h)
  }
})
test('four compiled WASM modules',()=>{
  for(const k of ['matvec','shared','index','index-solo'])assert(WebAssembly.validate(read('../src/'+k+'.wasm')))
})
test('tokenization preserves IDS, Unicode and punctuation',()=>{
  const t=tokenize('山[沐⿰]水\n𬭼，',{layout:true,mapPunctuation:true})
  assert.deepEqual(t.tokens,[{char:'山'},{raw:'沐⿰'},{char:'水'},{char:'𬭼'},{char:',',original:'，'}])
  assert.equal(t.flow,'ggg\ngg')
  assert.throws(()=>tokenize('山'.repeat(65)))
  assert.throws(()=>tokenize('山 水'))
  assert.throws(()=>tokenize('[⿰氵木'))
})
test('round-trip and cutting do not alter the original',()=>{
  const back=Result.from(r.toJSONRecord())
  assert.deepEqual([...back],[row])
  const cut=back.cut(.5,1)
  assert.equal(cut[0].ink.length,1)
  assert.equal(back[0].ink.length,3)
  assert(!cut.completed)
  assert.throws(()=>cut.append('水'))
  assert.equal(r.strokes[0].length,2)
  assert.throws(()=>Result.from({...r.toRecord(),glyphs:r.placed}))
  assert.throws(()=>r.toSVG({color:'red'}))
})
test('layout and replay are independent of inference',()=>{
  const view=r.layout({direction:'vertical',fontSize:42}).fit(420,300).move(1,3).scale(1.2).rotate(20)
  assert.match(view.replay(),/<animate/)
  assert.deepEqual(view[0].ink,row.ink)
  assert.equal(view.placed[0].space,'layout')
  assert.throws(()=>new Layout({bounds:[0,0,-1,2]}))
  assert.throws(()=>new Layout({font:2}))
})
test('import outside a browser is side-effect free',async()=>{
  await assert.rejects(Bimo.load(),/浏览器/)
  await assert.rejects(Bimo.clearCache({scope:'invalid'}))
  assert(!(await Bimo.cacheInfo()).available)
})
test('reject missing, truncated and same-size incorrect Bimo downloads',async t=>{
  t.after(()=>{delete globalThis.location})
  globalThis.location=new URL('http://127.0.0.1/')
  const io=await LocalAssets.create({cache:'off'})
  const name='style/default.json'
  const mock=t.mock.method(globalThis,'fetch',async()=>new Response('',{status:404}))
  await assert.rejects(io.read(name),/404/)
  for(const n of [2,FILES[name][0],FILES[name][0]+1]){
    mock.mock.mockImplementation(async()=>new Response(new Uint8Array(n)))
    await assert.rejects(io.read(name),/校验失败|长度不符/)
  }
  assert.equal(io.network,0)
})

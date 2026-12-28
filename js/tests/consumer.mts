import {Bimo,Layout,Result,tokenize,VERSION,REVISION} from '@barium3/bimo'
import type {InkRecord,Point,Stats,Box,WriteOptions,Glyph} from '@barium3/bimo'
const pen=await Bimo.load({workers:3,cache:'auto',indexMiB:4,indexURL:'/default.bimo',assets:new URL('/assets/',location.href)})
const style=pen.style.mix([pen.defaultStyle,pen.explore({seed:42})])
const stats:Stats=await pen.prepare({style})
const bounds:Box=[0,0,240,120]
const opts:WriteOptions={layout:new Layout({bounds,direction:'vertical'}),style,continuous:true}
const r:Result=await pen.write('山[沐⿰]水',opts)
const g:Glyph=r[0]
const record:InkRecord=r.fit(500,320).rotate(15).toRecord()
const svg:string=Result.from(record,pen).move(3,0).toSVG()
const cut=r.cut(0.5,2)
await pen.write('山[沐⿰]水',{prefix:cut})
await r.append('木')
const c=await pen.compose('⿰氵木')
for await (const event of pen.stream('木')){const p:Point=event.point;console.log(p,event.index)}
console.log(stats,tokenize('山'),svg,VERSION,REVISION,g,c,pen.stats?.prep)
pen.close()
await Bimo.clearCache({scope:'custom'})
// @ts-expect-error unknown caching modes must not typecheck
await Bimo.load({cache:'disk'})
// @ts-expect-error unsupported layout directions must not typecheck
new Layout({direction:'sideways'})
// @ts-expect-error only a 0 or 1 can mark the start of a stroke
const p:Point=[0,1,2]

import {Engine} from './core.mjs'
import {attachIndex,teachers,solve} from './bank.mjs'

let net,ctx,style,context
function run({type,payload},send){
  if(type==='teachers')return teachers(net,ctx,payload)
  if(type==='solve')return solve(ctx,payload)
  if(type==='glyph'){
    const {item,code,live,abort,serial}=payload
    if(!style||!style.every((x,i)=>x===code[i])){
      style=code
      context=net.context(code)
    }
    const it=net.trace(item.plan||net.native(item.id,context.style),context.delta)
    let cur,ink=[],chunk=[],last=performance.now()
    while(!(cur=it.next()).done){
      ink.push(cur.value)
      if(abort&&ink.length%8===0&&Atomics.load(abort,0)!==serial){it.return();return null}
      if(live){
        chunk.push(cur.value)
        const now=performance.now()
        if(ink.length<=2||now-last>=8||cur.value[2]){send(chunk);chunk=[];last=now}
      }
    }
    if(chunk.length)send(chunk)
    return {ink,cap:cur.value}
  }
  throw Error('未知工作类型')
}
onmessage=async({data})=>{
  try{
    if(data.type==='init')net=await Engine.attach(data.payload.bundle,data.payload.lane)
    else if(data.type==='detach')ctx=null
    else if(data.type==='attach')ctx=await attachIndex(data.payload)
    else return postMessage({value:run(data,points=>postMessage({points}))})
    postMessage({value:true})
  }catch(e){if(net)net.arena=null;postMessage({error:e.message})}
}

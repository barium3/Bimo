// IDS and role-aware descriptors, mirroring Bimo structure/features and components.
const ops=[...'⿰⿱⿲⿳⿴⿵⿶⿷⿸⿹⿺⿻⿼⿽'], layouts=['',...ops], arity=c=>'⿲⿳'.includes(c)?3:2
const flatten=t=>Array.isArray(t)?t.map(flatten).join(''):t
const inc=(m,k,v=1)=>m.set(k,(m.get(k)||0)+v)
const group=op=>!op?'独体':({'⿰':'左右','⿱':'上下','⿲':'三分','⿳':'三分','⿻':'交叠'})[op]||'包围'
function parse(s){
  if(!s)return null
  const tokens=s.match(/&[^;]+;|\{\d+\}|./gu)||[]
  let i=0
  function take(){
    const c=tokens[i++]
    if(ops.includes(c))return [c,...Array.from({length:arity(c)},take)]
    if(!c||(!/^[&{]/.test(c)&&(c.codePointAt(0)<0x2e80||'？〾〓⿾⿿㇯'.includes(c))))throw Error()
    return c
  }
  try {const t=take();return Array.isArray(t)&&i===tokens.length?t:null}catch{return null}
}
const depth=t=>Array.isArray(t)?1+Math.max(...t.slice(1).map(depth)):0
const leaf=c=>/^[\u2e80-\u2fdf\u31c0-\u31ee\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u{20000}-\u{323ae}\u{323b0}-\u{3347e}〇]$/u.test(c)
function formula(raw,spell){
  const s=[...raw.replace(/\s/g,'')]
  if(!s.length||s.length>96)throw Error('结构式长度应在 1 到 96 之间')
  let ids,label=''
  if(s.length===2&&ops.includes(s[1])&&leaf(s[0])){
    label=s[0];ids=spell(label)
    if(!ids)throw Error('没有“'+label+'”的拆分，请直接输入部件')
    if(ids[0]!==s[1])throw Error('已知拆分为 '+ids+'，如需改变布局请直接输入部件')
  }else{
    if(!s.every(c=>ops.includes(c)||leaf(c)))throw Error('请使用汉字、偏旁或笔画符号')
    if(ops.includes(s[0]))ids=s.join('')
    else if(ops.includes(s[1])&&s.length===arity(s[1])+1&&s.filter(c=>c===s[1]).length===1)ids=[s[1],s[0],...s.slice(2)].join('')
    else if(ops.includes(s.at(-1))&&s.length===arity(s.at(-1))+1)ids=[s.at(-1),...s.slice(0,-1)].join('')
    else throw Error('混合文本请用方括号，例如 山[⿰氵木]水')
  }
  const tree=parse(ids)
  if(!tree||depth(tree)>8)throw Error('结构式的部件数量不对或嵌套超过 8 层')
  return {raw,tree,ids,label}
}
export function tokenize(text,{layout,mapPunctuation,maxGlyphs=64,compose=false}={}){
  if(typeof text!=='string'||!text.trim())throw Error('请输入文字或结构式')
  if(text.length>8192)throw Error('输入过长')
  if(!Number.isInteger(maxGlyphs)||maxGlyphs<1||maxGlyphs>64)throw Error('单次上限为 64 个书写单元')
  const tokens=[]
  let flow=''
  const op=c=>ops.includes(c)
  text=text.replace(/\r\n?/g,'\n')
  const chunks=compose?[text]:[...text].some(op)?text.match(/\[[^\[\]]*\]|[^\s\[\]]+|[\[\]]|\s+/gu):[text]
  for(const part of chunks){
    if(part==='['||part===']')throw Error('请补齐结构式两侧的方括号')
    if(compose||part.startsWith('[')||[...part].some(op)){
      const raw=part.startsWith('[')&&!compose?part.slice(1,-1):part
      tokens.push({raw});flow+='g'
    }else for(const c of part){
      if(/\s/u.test(c)){
        if(!layout)throw Error('空格与换行需要启用排版')
        flow+=c==='\n'?'\n':c==='\t'?'    ':' '
      }else{
        const alt=mapPunctuation&&({'，':',','！':'!','？':'?','：':':','；':';'})[c]
        tokens.push(alt?{char:alt,original:c}:{char:c})
        flow+='g'
      }
    }
  }
  if(!tokens.length||tokens.length>maxGlyphs)throw Error('请输入 1 至 '+maxGlyphs+' 个书写单元')
  return {tokens,flow}
}
export class Lexicon {
  constructor(vocab,ids,strokes,extended) {
    this.native=[...vocab.keys()].filter(c=>/^[一-鿿]$/u.test(c))
    this.labels=this.native.map(c=>vocab.get(c))
    this.known=new Set(this.native)
    this.ids=ids;this.strokes=strokes;this.extended=extended
    const trees=this.trees=new Map(),byrole=this.byrole=new Map(),bypart=this.bypart=new Map()
    const votes=new Map()
    this.groups=layouts.map(()=>[])
    this.native.forEach((c,i)=>{
      const t=parse(ids[c])
      this.groups[layouts.indexOf(t?.[0]||'')].push(i)
      if(!t)return
      trees.set(c,t)
      t.slice(1).forEach((child,j)=>{
        const p=flatten(child),role=t[0]+j+p
        inc(byrole,role);inc(bypart,p)
        if(!'⿰⿱'.includes(t[0]))return
        const other=flatten(t[2-j]),word=strokes[c],s=this.known.has(other)&&strokes[other]
        if(!word||!s||word.length<=s.length||!(j?word.startsWith(s):word.endsWith(s)))return
        if(!votes.has(role))votes.set(role,new Map())
        inc(votes.get(role),j?word.slice(s.length):word.slice(0,-s.length))
      })
    })
    this.codes=new Map()
    for(const [role,tally]of votes){
      const [s,n]=[...tally].sort((a,b)=>b[1]-a[1])[0]
      if(n>=2&&n>=.8*[...tally.values()].reduce((a,b)=>a+b,0))this.codes.set(role,s)
    }
  }
  describe(c,t,stroke=''){
    const op=t?.[0]||'', root=t?.slice(1)||[], parts=root.map(flatten)
    const rows=Array.from({length:6},()=>new Map())
    const [layout,first,last,transfer,syntax,link]=rows
    layout.set('global',1);layout.set('layout'+op,.62);layout.set('group'+group(op),.23)
    if(this.bypart.has(c))link.set('P'+c,.46)
    const support=parts.map((p,j)=>this.byrole.get(op+j+p)||0)
    const known=parts.map(p=>+this.known.has(p)),sub=parts.map(p=>this.bypart.get(p)||0)
    const visit=(child,operator,index,side,outer,w,trail)=>{
      const p=flatten(child),role=operator+index
      inc(side,'R'+role+p,w);inc(transfer,'P'+p,.54*w)
      if(trail.length)inc(side,'A'+outer+p,.58*w)
      if(trail.length===3||trail.includes(p))return
      const nested=Array.isArray(child),tree=nested?child:this.trees.get(p)
      if(!tree)return
      inc(side,'shape'+outer+tree[0],.22*w)
      tree.slice(1).forEach((z,j)=>visit(z,tree[0],j,side,outer,(nested?.53:.36)*w,[...trail,p]))
    }
    root.forEach((child,j)=>visit(child,op,j,j?last:first,op+j,1,[]))
    const l=stroke.length
    if(l){
      for(let j=Math.max(1,l-3);j<l+4;j++){
        syntax.set('len'+j,.135*(1-Math.abs(j-l)/4))
        syntax.set('size'+op+j,.105*(1-Math.abs(j-l)/4))
      }
      for(let n=1;n<=Math.min(5,l);n++){
        const w=[0,.18,.19,.24,.24,.22][n]
        syntax.set('start'+stroke.slice(0,n),w);syntax.set('end'+stroke.slice(-n),w)
        if(n===1)continue
        for(let i=0;i<=l-n;i++){
          const word=stroke.slice(i,i+n)
          inc(syntax,'s'+word,w*.36/((l-n+1)**.28))
          if(n<=3){
            const pos=(i+.5*n)*4/l-.5,b=Math.floor(pos)
            for(const k of [b,b+1])inc(syntax,'loc'+k+word,w*.5*(1-Math.abs(pos-k)))
          }
        }
      }
    }
    const g=!root.length?'无拆分':Math.min(...support)>0?'同位齐全':known.every((a,i)=>a||sub[i])?'需跨位':'缺部件'
    const z=[...layouts.map(o=>+(op===o)),l/16,root.length/2,+!!l]
    for(let i=0;i<3;i++)z.push(...(i<parts.length?[+(support[i]===0),Math.log1p(support[i])*.35,known[i],Math.log1p(sub[i])*.35]:[0,0,0,0]))
    return {rows,z,layout:layouts.indexOf(op),meta:{char:c,ids:t?flatten(t):'',layout:group(op),support,group:g,strokes:l,via:'structure'}}
  }
  // Inverted sparse matrix of native features. Only features occurring at least twice survive.
  columns(){
    const cols=new Map(),f=Math.fround
    this.native.forEach((c,i)=>{
      const merged=new Map()
      for(const row of this.describe(c,this.trees.get(c),this.strokes[c]).rows)
        for(const [key,v] of row)merged.set(key,f((merged.get(key)||0)+v))
      for(const [key,v] of merged){
        if(!cols.has(key))cols.set(key,[])
        cols.get(key).push(i,v)
      }
    })
    const names=[...cols.keys()].filter(k=>cols.get(k).length>=4).sort()
    this.lookup=new Map(names.map((k,i)=>[k,i]))
    return names.map(k=>cols.get(k))
  }
  spell(c){return this.ids[c]||this.extended[c]}
  expand(t,d=0,seen=[]){
    if(d>=3)return t
    if(Array.isArray(t))return [t[0],...t.slice(1).map(c=>this.expand(c,d+1,seen))]
    if(seen.includes(t)||this.known.has(t)||this.bypart.has(t)||[...t].length!==1)return t
    const branch=parse(this.spell(t))
    return branch?this.expand(branch,d,[...seen,t]):t
  }
  stroke(t,role){
    if(typeof t==='string')return this.codes.get(role)||this.strokes[t]||''
    if(!'⿰⿱⿲⿳'.includes(t[0]))return ''
    const seq=t.slice(1).map((z,i)=>this.stroke(z,t[0]+i+flatten(z)))
    return seq.every(Boolean)?seq.join(''):''
  }
  record(token){
    if(token.raw===undefined){
      const c=token.char
      if(!this.strokes[c])throw Error('未收录“'+c+'”，请直接提供部件，例如 ⿰氵木')
      return this.describe(c,parse(this.ids[c]),this.strokes[c])
    }
    const {tree,raw,label,ids}=formula(token.raw,c=>this.spell(c))
    const t=this.expand(tree),stroke=this.stroke(tree)||this.stroke(t)
    const result=this.describe('',t,stroke)
    const seen=v=>Array.isArray(v)?v.slice(1).some(seen):this.bypart.has(v)||this.known.has(v)||this.strokes[v]
    if(!stroke){
      const missing=t.slice(1).filter(v=>!seen(v)&&!this.bypart.has(flatten(v)))
      if(missing.length)throw Error('缺少可用部件特征，请继续拆分 '+missing.map(flatten).join('、'))
      if(!result.rows.slice(1,4).some(m=>[...m.keys()].some(k=>'RPA'.includes(k[0])&&this.lookup.has(k))))throw Error('没有可用特征，请改用更小的部件')
    }
    Object.assign(result.meta,{char:label||ids,query:raw,ids,effective:flatten(t),stroke_code:stroke,via:'compose',named:!!label,root_lookup:false})
    return result
  }
}

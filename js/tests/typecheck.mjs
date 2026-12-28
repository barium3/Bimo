import {createRequire} from 'node:module'
import {resolve} from 'node:path'
const ts=createRequire(import.meta.url)('typescript')
const program=ts.createProgram([resolve(process.argv[2]||'tests/consumer.mts')],{
  noEmit:true,strict:true,target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.NodeNext,moduleResolution:ts.ModuleResolutionKind.NodeNext,
  types:[],skipLibCheck:false
})
const errors=ts.getPreEmitDiagnostics(program)
if(errors.length)throw Error(ts.formatDiagnosticsWithColorAndContext(errors,{
  getCanonicalFileName:s=>s,getCurrentDirectory:process.cwd,getNewLine:()=>'\n'
}))
console.log('TypeScript '+ts.version+' strict, NodeNext · OK')

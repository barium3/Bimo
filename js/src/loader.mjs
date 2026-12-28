import {openDB} from './cache.mjs'
import {Pages} from './pages.mjs'
import {importDefault} from './packed.mjs'
onmessage=async({data})=>{
  let db
  try{
    db=await openDB()
    const pages=new Pages({db,indexMiB:1},'default','default')
    const meta=await importDefault(pages,data.indexURL)
    postMessage({meta})
  }catch(e){postMessage({error:e.message})}
  finally{db?.close();self.close()}
}

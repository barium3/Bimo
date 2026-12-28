// Disposable, isolated headless Chrome. CDP via inherited pipes only, never an open debugger port.
import {spawn,execFileSync} from 'node:child_process'
import {once} from 'node:events'
import {createInterface} from 'node:readline'
import {mkdtempSync,rmSync,mkdirSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
export const wait=ms=>new Promise(r=>setTimeout(r,ms))
export const run=(cmd,args)=>execFileSync(cmd,args,{encoding:'utf8'}).trim()
export const rss=pid=>+run('/bin/ps',['-p',String(pid),'-o','rss='])/1024
export async function session(page,fn,options={}){
  mkdirSync('results',{recursive:true})
  const server=options.offline?null:spawn(process.execPath,[options.bin||'bin/bimo-serve.mjs','--assets',options.assets||process.env.BIMO_TEST_ASSETS||process.env.BIMO_HOME||'../assets','--port','0',...options.solo?['--solo']:[],...options.index?['--index',options.index]:[]],{stdio:['ignore','pipe','inherit']})
  let chrome,profile
  try {
    const lines=server?createInterface({input:server.stdout}):null
    const [url]=options.offline?[options.offline]:await Promise.race([once(lines,'line'),once(server,'exit').then(()=>{throw Error('static host shutdown')})])
    if(!/^http:\/\/127\.0\.0\.1:\d+\/$/.test(url)) throw Error(url)
    profile=options.profile||mkdtempSync(join(tmpdir(),'bimo-lab-'))
    chrome=spawn(process.env.BIMO_CHROME||(process.platform==='darwin'?'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome':'google-chrome'),[
      '--headless=new','--disable-background-networking','--no-first-run','--no-default-browser-check',
      '--disable-extensions','--disable-sync','--disable-component-update','--disable-features=Translate,MediaRouter',
      '--renderer-process-limit=1','--remote-debugging-pipe','--user-data-dir='+profile,'about:blank'
    ],{stdio:['ignore','ignore','pipe','pipe','pipe']})
    let buffer='',counter=0, sid, errors=[],urls=[],stderr=''
    const pending=new Map()
    chrome.stderr.setEncoding('utf8').on('data',b=>stderr=(stderr+b).slice(-1500))
    chrome.on('exit',()=>{
      for(const [,job] of pending) job.reject(Error('Chrome exited '+stderr))
    })
    chrome.stdio[4].setEncoding('utf8').on('data',b=>{
      buffer+=b
      let j
      while((j=buffer.indexOf('\0'))>=0) {
        const msg=JSON.parse(buffer.slice(0,j))
        buffer=buffer.slice(j+1)
        const job=pending.get(msg.id)
        if(job){
          pending.delete(msg.id)
          if(msg.error) job.reject(Error(JSON.stringify(msg.error)))
          else job.resolve(msg.result)
        } else if(msg.method==='Runtime.exceptionThrown') errors.push(msg.params.exceptionDetails.exception?.description)
        else if(msg.method==='Network.requestWillBeSent') urls.push(msg.params.request.url)
        else if(msg.method==='Log.entryAdded' && msg.params.entry.level==='error') errors.push(msg.params.entry.text)
      }
    })
    const call=(method,params={},sessionId)=>new Promise((resolve,reject)=>{
      const id=++counter
      pending.set(id,{resolve,reject})
      chrome.stdio[3].write(JSON.stringify({method,params,sessionId,id})+'\0')
    })
    const tab=(method,params)=>call(method,params,sid)
    const ev=async expression=>{
      const r=await tab('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true})
      if(r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description||JSON.stringify(r.exceptionDetails))
      return r.result.value
    }
    const until=async (expr,timeout=15000)=>{
      const start=Date.now()
      while(Date.now()-start<timeout){if(await ev(expr)) return; await wait(50)}
      throw Error('timeout '+expr+' '+JSON.stringify(errors))
    }
    const target=(await call('Target.getTargets')).targetInfos.find(t=>t.type==='page')
    sid=(await call('Target.attachToTarget',{targetId:target.targetId,flatten:true})).sessionId
    await tab('Runtime.enable');await tab('Page.enable');await tab('Network.enable');await tab('Log.enable')
    if(options.mobile){
      const {width,height,dpr=2,cores=4,slow=1}=options.mobile
      await tab('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:dpr,mobile:true})
      await tab('Emulation.setTouchEmulationEnabled',{enabled:true,maxTouchPoints:5})
      await tab('Emulation.setHardwareConcurrencyOverride',{hardwareConcurrency:cores})
      if(slow>1)await tab('Emulation.setCPUThrottlingRate',{rate:slow})
    }
    if(options.offline)await tab('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0})
    await tab('Page.navigate',{url:url+page})
    await wait(120)
    await until('location.href==='+JSON.stringify(url+page)+' && document.readyState==="complete"')
    const version=(await call('Browser.getVersion')).product
    const renderers=async()=>(await call('SystemInfo.getProcessInfo')).processInfo.filter(p=>p.type==='renderer')
    console.log(version,await renderers())
    const stopServer=async()=>{if(server&&server.exitCode===null&&!server.killed){const end=once(server,'exit');server.kill();await end}}
    await fn({call,tab,ev,until,version,renderers,errors,urls,url,stopServer})
    if(errors.length) throw Error(JSON.stringify(errors))
    await call('Browser.close').catch(()=>{})
  } finally {
    server?.kill()
    if(chrome && chrome.exitCode===null) {
      const exited=once(chrome,'exit')
      if(await Promise.race([exited,wait(900)])===undefined) {chrome.kill();await exited}
    }
    if(profile&&!options.profile) rmSync(profile,{recursive:true,force:true,maxRetries:3,retryDelay:100})
  }
}
export async function shell(ev,until){
  await ev("navigator.serviceWorker.register('/app-worker.js').then(()=>navigator.serviceWorker.ready).then(()=>true)")
  await until('!!navigator.serviceWorker.controller')
}

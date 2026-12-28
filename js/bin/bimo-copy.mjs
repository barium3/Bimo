#!/usr/bin/env node
// Keep the URL graph intact for plain HTML, import maps and bundlers with static directories.
import {copyFileSync,mkdirSync,readdirSync,constants} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {join,resolve} from 'node:path'
const target=process.argv[2]
if(!target||target==='--help'){
  console.log('bimo-copy <new-directory>')
  process.exit(target?0:1)
}
const src=fileURLToPath(new URL('../src/',import.meta.url))
const dest=resolve(target)
mkdirSync(dest,{recursive:true})
if(readdirSync(dest).length)throw Error('请指定空目录，避免混用多个版本')
const names=readdirSync(src).filter(k=>/\.(wasm|mjs)$/.test(k))
for(const k of names)copyFileSync(join(src,k),join(dest,k),constants.COPYFILE_EXCL)
console.log(names.length+' SDK files copied to '+dest)

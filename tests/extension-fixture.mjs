import {readdir,access} from 'node:fs/promises'
export async function extensionEntries(root=new URL('../frontend/src/extensions/',import.meta.url)){
  const entries={}
  for(const dir of await readdir(root,{withFileTypes:true})){
    if(!dir.isDirectory())continue
    const entry=new URL(dir.name+'/index.js',root)
    try{await access(entry)}catch{continue}
    entries['./'+dir.name+'/index.js']=()=>import(entry.href)
  }
  return entries
}

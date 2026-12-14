import {readdir,access,readFile} from 'node:fs/promises'
export async function extensionEntries(root=new URL('../../../frontend/src/extensions/',import.meta.url),backend=new URL('../../../backend/extensions/',import.meta.url)){
  const entries={},manifests={}
  for(const dir of await readdir(root,{withFileTypes:true})){
    if(!dir.isDirectory())continue
    const entry=new URL(dir.name+'/index.js',root)
    try{await access(entry)}catch{continue}
    entries['./'+dir.name+'/index.js']=()=>import(entry.href)
  }
  for(const item of await readdir(backend,{withFileTypes:true})){
    const file=item.isDirectory()?new URL(item.name+'/extension.json',backend):null
    if(!file)continue
    try{manifests[file.href]=JSON.parse(await readFile(file,'utf8'))}catch(e){if(e.code!=='ENOENT')throw e}
  }
  return {entries,manifests}
}

import {api,query} from './api.js'

// One request per directory/revision, shared by the list and tree. A new
// revision never clears the old rendered rows while the replacement loads.
export function createFolderLoader(fetchFolder=(root,path)=>api('/folders/'+encodeURIComponent(root)+'?'+query({path}))) {
  const cache=new Map(), pending=new Map()
  const key=(root,path)=>JSON.stringify([root,path])
  function peek(root,path,revision) {
    const item=cache.get(key(root,path))
    return item?.revision===revision?item.rows:null
  }
  function load(root,path,revision) {
    const k=key(root,path), existing=peek(root,path,revision)
    if(existing!==null) return Promise.resolve(existing)
    const requestKey=JSON.stringify([root,path,revision])
    if(pending.has(requestKey)) return pending.get(requestKey)
    const task=Promise.resolve().then(()=>fetchFolder(root,path)).then(rows=>{
      if(!Array.isArray(rows)) throw new Error('Invalid directory response')
      const old=cache.get(k)
      if(!old||old.revision<=revision){cache.delete(k);cache.set(k,{revision,rows})}
      while(cache.size>256)cache.delete(cache.keys().next().value)
      return rows
    }).finally(()=>pending.delete(requestKey))
    pending.set(requestKey,task)
    return task
  }
  return {load,peek}
}
export function folderSize(bytes) {
  if(!Number.isFinite(bytes)||bytes<0)return '—'
  const units=['B','KiB','MiB','GiB','TiB'];let i=0
  while(bytes>=1024&&i<units.length-1){bytes/=1024;i++}
  return `${i===0?bytes:bytes.toFixed(bytes>=100?0:1)} ${units[i]}`
}
export function folderSummary(row) {
  if(row.music_count===undefined)return '目录'
  return `${row.music_count} 首音乐 · ${folderSize(row.music_size)}`
}

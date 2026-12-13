import {api,query} from '../../core/http/api.js'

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

export const folderSearchScopes=Object.freeze([
  {value:'all',label:'全部音乐库'},
  {value:'library',label:'当前音乐库'},
  {value:'folder',label:'当前目录'}
])
export function folderSearchScope(value,fallback='all') {
  return folderSearchScopes.some(x=>x.value===value)?value:fallback
}

// Directory search is intentionally separate from the tree/list browse cache.
// All roots and retries share a bounded request queue; a changed search cancels
// queued work and discards responses from the previous generation.
export function createFolderSearch(fetchFolder=(root,path,q,signal)=>api('/folders/'+encodeURIComponent(root)+'?'+query({path,q}),'GET',undefined,signal),limit=2) {
  let generation=0,active=0,queue=[],controller=new AbortController()
  function cancel(){
    generation++;controller.abort();controller=new AbortController()
    for(const task of queue)task.resolve(null)
    queue=[]
  }
  function pump(){
    while(active<limit&&queue.length){
      const task=queue.shift();active++
      Promise.resolve().then(()=>task.generation===generation?fetchFolder(task.root,task.path,task.term,task.signal):null).then(rows=>{
        if(task.generation!==generation)return null
        if(!Array.isArray(rows))throw new Error('Invalid directory response')
        return {rows,error:''}
      }).catch(e=>task.generation===generation?{rows:[],error:e?.message||String(e)}:null).then(result=>task.resolve(task.generation===generation?result:null)).finally(()=>{active--;pump()})
    }
  }
  function request(root,path,term){
    return new Promise(resolve=>{queue.push({root,path,term,resolve,generation,signal:controller.signal});pump()})
  }
  return {request,cancel}
}

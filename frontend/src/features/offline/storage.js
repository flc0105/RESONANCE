// Keep large audio Blobs out of all list queries. Commit all parts in one transaction.
const stores=['tracks','audio','covers','lyrics','temporary']
let connection
function open(){if(!connection)connection=new Promise((resolve,reject)=>{
  const request=indexedDB.open('resonance-offline')
  request.onupgradeneeded=()=>{for(const name of stores)if(!request.result.objectStoreNames.contains(name))request.result.createObjectStore(name)}
  request.onsuccess=()=>{const db=request.result;db.onversionchange=()=>{db.close();connection=null};resolve(db)}
  request.onerror=()=>reject(request.error)
  request.onblocked=()=>reject(new Error('离线数据库被其他页面占用'))
}).catch(error=>{connection=null;throw error});return connection}
async function transaction(names,mode,work,signal){const db=await open();return new Promise((resolve,reject)=>{
  if(signal?.aborted){reject(new DOMException('已取消','AbortError'));return}
  const tx=db.transaction(names,mode);let result
  const cancel=()=>{try{tx.abort()}catch{}};signal?.addEventListener('abort',cancel,{once:true})
  const cleanup=()=>signal?.removeEventListener('abort',cancel)
  tx.oncomplete=()=>{cleanup();resolve(result?.result)};tx.onabort=()=>{cleanup();reject(tx.error||new DOMException('存储操作已取消','AbortError'))}
  try{result=work(tx)}catch(e){try{tx.abort()}catch{}cleanup();reject(e)}
})}
export const list=()=>transaction(['tracks'],'readonly',tx=>tx.objectStore('tracks').getAll())
export const listIds=()=>transaction(['tracks'],'readonly',tx=>tx.objectStore('tracks').getAllKeys())
export const get=(name,id)=>transaction([name],'readonly',tx=>tx.objectStore(name).get(id))
export const save=(meta,audio,cover,lyrics,signal)=>transaction(['tracks','audio','covers','lyrics'],'readwrite',tx=>{
  for(const [name,value] of Object.entries({tracks:meta,audio,covers:cover,lyrics}))tx.objectStore(name).put(value,meta.id)
},signal)
export const remove=(ids)=>transaction(['tracks','audio','covers','lyrics'],'readwrite',tx=>{for(const id of ids)for(const name of ['tracks','audio','covers','lyrics'])tx.objectStore(name).delete(id)})
export const putTemporary=(blob)=>transaction(['temporary'],'readwrite',tx=>tx.objectStore('temporary').put(blob,'current'))
export const clearTemporary=()=>transaction(['temporary'],'readwrite',tx=>tx.objectStore('temporary').clear())

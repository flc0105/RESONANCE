// Server-provided credit segments must reproduce the original visible tag exactly.
export function validArtistParts(text,parts){
  return typeof text==='string'&&Array.isArray(parts)&&parts.length>0&&parts.every(p=>p&&typeof p.text==='string'&&p.text.length>0&&(p.id===undefined||Number.isSafeInteger(p.id)&&p.id>0))&&parts.map(p=>p.text).join('')===text
}
export function artistCreditParts(track,primary=false,online=true){
  const field=primary?'albumartist':'artist',text=track?.[field]||'',parts=track?.[field+'_links']
  return online&&validArtistParts(text,parts)?parts:[{text}]
}

export const artistCreditLookupKey=Symbol('artistCreditLookup')
// Queue and downloaded metadata can outlive a library revision. Resolve only
// visible credits, sharing one bounded request across all mounted instances.
export function createArtistCreditLookup(request){
  let current=null
  function invalidate(){current?.controller.abort();current=null}
  function read(id,revision){
    if(!id)return Promise.resolve(null)
    if(!current||current.revision!==revision){invalidate();current={revision,cache:new Map(),pending:new Map(),controller:new AbortController()}}
    const state=current
    if(!state.cache.has(id)){
      const promise=new Promise(resolve=>state.pending.set(id,resolve));state.cache.set(id,promise)
      if(state.pending.size===1)queueMicrotask(()=>flush(state))
    }
    return state.cache.get(id)
  }
  async function flush(state){
    const entries=[...state.pending];state.pending.clear()
    for(let i=0;i<entries.length;i+=500){
      const batch=entries.slice(i,i+500)
      if(current!==state){batch.forEach(([,resolve])=>resolve(null));continue}
      try{
        const rows=await request(batch.map(([id])=>id),state.controller.signal),byId=new Map(rows.map(row=>[row.id,row]))
        for(const [id,resolve] of batch)resolve(current===state?byId.get(id)||null:null)
      }catch{
        for(const [id,resolve] of batch){state.cache.delete(id);resolve(null)}
      }
    }
  }
  return {read,invalidate}
}

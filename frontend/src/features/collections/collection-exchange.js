// The same explicit choices drive the preview counts and the committed order.
export function importFormat(name){
  const suffix=String(name||'').toLowerCase().match(/\.([^.]+)$/)?.[1]
  return ['json','m3u8'].includes(suffix)?suffix:''
}
export function initialSelections(entries){return Object.fromEntries(entries.flatMap((row,i)=>row.candidates.length===1?[[i,row.candidates[0]]]:[]))}
export function selectedTracks(entries,selections){
  return entries.flatMap((row,i)=>row.candidates.includes(selections[i])?[selections[i]]:[])
}
export function downloadCollection(result,format){
  const name=(result.name||'Playlist').replace(/[\\/:*?"<>|\x00-\x1f]/g,'_').trim()||'Playlist'
  const blob=new Blob([result.text],{type:format==='json'?'application/json;charset=utf-8':'audio/x-mpegurl;charset=utf-8'})
  const url=URL.createObjectURL(blob),link=document.createElement('a')
  link.href=url;link.download=name+'.'+format;document.body.append(link);link.click();link.remove()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}

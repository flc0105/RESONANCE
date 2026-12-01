// Navigation state only. No API results or audio are retained here.
export function createLibraryPositions(max=128){
 const entries=new Map()
 return {
  get(path){return entries.get(path)||{top:0,count:0}},
  remember(path,top,count){
   if(!path||!Number.isFinite(top)||!Number.isInteger(count)||count<0)return
   entries.delete(path);entries.set(path,{top:Math.max(0,top),count})
   while(entries.size>max)entries.delete(entries.keys().next().value)
  },
  clear(){entries.clear()}
 }
}
export const libraryPositions=createLibraryPositions()
// Reload the previously visible number of items through the normal API, never from cache.
export async function fetchLibraryPages(fetchPage,{offset=0,count=100,pageSize=100,isCurrent=()=>true}={}){
 const items=[];let total=0
 do{
  if(!isCurrent())return null
  const result=await fetchPage(offset+items.length,Math.min(pageSize,Math.max(1,count-items.length)))
  if(!isCurrent())return null
  total=result.total;items.push(...result.items)
  if(!result.items.length||offset+items.length>=total)break
 }while(items.length<count)
 return {items,total}
}

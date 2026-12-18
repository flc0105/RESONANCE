// Navigation preferences affect presentation only, never route availability.
export const navigationPreferencesKey=Symbol('navigationPreferences')
export const NAVIGATION_STORAGE_KEY='resonance.navigation'
const required=new Set(['/home','/albums','/artists','/tracks','/settings'])
export const isRequiredNavigation=path=>required.has(path)
const groupId=group=>group.label.toLowerCase()
const validPath=path=>typeof path==='string'&&/^\/(?!\/)[^?#\\\s]+$/.test(path)
const paths=value=>Array.isArray(value)?[...new Set(value.filter(validPath))]:[]
const empty=()=>({hidden:[],order:{}})
export function normalizeNavigationPreferences(value){
  if(!value||typeof value!=='object'||Array.isArray(value))return empty()
  const order=value.order&&typeof value.order==='object'&&!Array.isArray(value.order)?value.order:{}
  return {hidden:paths(value.hidden).filter(path=>!isRequiredNavigation(path)),order:Object.fromEntries(Object.entries(order).filter(([id,list])=>/^[a-z]+$/.test(id)&&Array.isArray(list)).map(([id,list])=>[id,paths(list)]).filter(([,list])=>list.length))}
}
export function readNavigationPreferences(storage){
  try{return normalizeNavigationPreferences(JSON.parse(storage.getItem(NAVIGATION_STORAGE_KEY)))}catch{return empty()}
}
export function saveNavigationPreferences(storage,value){
  const preferences=normalizeNavigationPreferences(value)
  try{
    if(preferences.hidden.length||Object.keys(preferences.order).length)storage.setItem(NAVIGATION_STORAGE_KEY,JSON.stringify(preferences))
    else storage.removeItem(NAVIGATION_STORAGE_KEY)
    return true
  }catch{return false}
}
export function isNavigationVisible(path,preferences){return isRequiredNavigation(path)||!preferences.hidden.includes(path)}
export function orderedNavigationGroups(groups,preferences){
  return groups.map(group=>{
    const order=preferences.order[groupId(group)]
    if(!order?.length)return group
    const items=new Map(group.items.map(item=>[item[0],item]))
    const sorted=[]
    for(const path of order){if(items.has(path)){sorted.push(items.get(path));items.delete(path)}}
    return {...group,items:[...sorted,...items.values()]}
  })
}
export function visibleNavigationGroups(groups,preferences,offline){
  if(offline)return groups
  return orderedNavigationGroups(groups,preferences).map(group=>({...group,items:group.items.filter(([path])=>isNavigationVisible(path,preferences))})).filter(group=>group.items.length)
}
export function setNavigationVisibility(preferences,path,visible){
  if(isRequiredNavigation(path)||!validPath(path))return preferences
  const hidden=preferences.hidden.filter(value=>value!==path)
  if(!visible)hidden.push(path)
  return {...preferences,hidden}
}
export function moveNavigationItem(preferences,group,path,delta){
  const [ordered]=orderedNavigationGroups([group],preferences),current=ordered.items.map(item=>item[0])
  const index=current.indexOf(path),target=index+delta
  if(index<0||Math.abs(delta)!==1||target<0||target>=current.length)return preferences
  const next=[...current];[next[index],next[target]]=[next[target],next[index]]
  const id=groupId(group),stored=preferences.order[id]||[]
  // Retain slots for temporarily unavailable plugin pages when moving active items.
  const all=[...stored,...current.filter(key=>!stored.includes(key))],active=new Set(current)
  let i=0
  return {...preferences,order:{...preferences.order,[id]:all.map(key=>active.has(key)?next[i++]:key)}}
}

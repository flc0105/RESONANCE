// Online bottom tabs are independent of sidebar visibility and order.
export const mobileNavigationPreferencesKey=Symbol('mobileNavigationPreferences')
export const MOBILE_NAVIGATION_STORAGE_KEY='resonance.mobileNavigation'
const defaults=['/folders','/lyrics']
const validPath=path=>typeof path==='string'&&/^\/(?!\/)[^?#\\\s]+$/.test(path)&&!['/home','/menu'].includes(path)
export function normalizeMobileNavigation(value){
  const pair=Array.isArray(value)?[value[0],value[1]].map(path=>validPath(path)?path:null):[null,null]
  if(pair[0]===pair[1])pair[1]=null
  for(let i=0;i<2;i++)if(!pair[i])pair[i]=defaults.find(key=>!pair.includes(key))
  return pair
}
export function readMobileNavigation(storage){
  try{return normalizeMobileNavigation(JSON.parse(storage.getItem(MOBILE_NAVIGATION_STORAGE_KEY)))}catch{return [...defaults]}
}
export function saveMobileNavigation(storage,value){
  const pair=normalizeMobileNavigation(value)
  try{
    if(pair.every((path,i)=>path===defaults[i]))storage.removeItem(MOBILE_NAVIGATION_STORAGE_KEY)
    else storage.setItem(MOBILE_NAVIGATION_STORAGE_KEY,JSON.stringify(pair))
    return true
  }catch{return false}
}
export function mobileNavigationCandidates(groups){
  const items=new Map()
  for(const group of groups)for(const item of group.items)if(validPath(item[0])&&!items.has(item[0]))items.set(item[0],item)
  return [...items.values()]
}
export function chooseMobileNavigation(value,index,path,candidates){
  const pair=normalizeMobileNavigation(value)
  if(![0,1].includes(index)||!candidates.some(item=>item[0]===path))return pair
  if(pair[1-index]===path)pair[1-index]=pair[index]
  pair[index]=path
  return pair
}
const shortLabels={'/playlists':'歌单','/favorites':'收藏','/now-playing':'播放','/credits':'Credits','/queue':'队列','/info':'曲目信息','/signal':'Signal Path','/sources':'音源分类'}
// Reserve all available selections first so an unavailable slot cannot steal the other slot.
export function resolveMobileNavigation(base,groups,value,offline=false){
  if(offline)return base
  const candidates=new Map(mobileNavigationCandidates(groups).map(item=>[item[0],item]))
  for(const item of base.slice(1,3))if(!candidates.has(item[0]))candidates.set(item[0],item)
  const pair=normalizeMobileNavigation(value),used=new Set(pair.filter(path=>candidates.has(path)))
  const selected=pair.map(path=>{
    const key=candidates.has(path)?path:[...defaults,...candidates.keys()].find(key=>!used.has(key)&&candidates.has(key))
    used.add(key)
    const item=candidates.get(key),original=base.find(n=>n[0]===key)
    return [key,original?.[1]||shortLabels[key]||item[1],item[2],item[1]]
  })
  return [base[0],...selected,base[3]]
}
// The router uses separate records for entity details, not nested parent records.
const detailParents=['/albums','/artists','/composers','/playlists']
export function navigationRoutePath(path){
  return detailParents.find(parent=>path.startsWith(parent+'/')&&path.slice(parent.length+1).length>0&&!path.slice(parent.length+1).includes('/'))||path
}
export function mobileRouteOwner(path,mobile){
  return mobile.find(item=>item[0]===path)?.[0]||mobile.find(item=>item[0]===navigationRoutePath(path))?.[0]||null
}

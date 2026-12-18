// Fixed regions: numeric slots, album shelf, listening statistics and library distributions.
export const HOME_LAYOUT_KEY='resonance.homeLayout'
export const HOME_STATS=[['favorites','收藏曲目'],['artists','艺术家'],['albums','专辑'],['tracks','曲目'],['duration','曲库总时长'],['size','音频文件容量'],['albumFavorites','收藏专辑'],['composers','作曲家数量'],['libraries','音乐库数量']].map(([value,label])=>({value,label}))
const defaults=['favorites','artists','albums','tracks']
export const HOME_SHELVES=[{id:'added',label:'最近添加'},{id:'played',label:'最近播放'},{id:'favorites',label:'收藏专辑'},{id:'random',label:'随机发现'},{id:'rediscover',label:'重温收藏'},{id:'anniversary',label:'历史上的今天'}]
export const HOME_RANKS=[
  {id:'artists',label:'最常听的艺术家',kind:'person',target:'artists',name:'name',default:true},
  {id:'albums',label:'最常听的专辑',kind:'album',target:'albums',name:'album',default:true},
  {id:'tracks',label:'最常听的曲目',kind:'track',name:'title',default:true},
  {id:'composer-ranking',label:'最常听的作曲家',kind:'person',target:'composers',name:'name'},
  {id:'genres',label:'最常听的流派',kind:'donut',name:'name'}
]
export const HOME_CHARTS=[
  {id:'calendar',label:'聆听日历',kind:'calendar'},
  {id:'sources',label:'音源',kind:'distribution',unit:'音源',path:'/sources',filter:'source',default:true},
  {id:'audioSpecs',label:'音频规格',kind:'distribution',unit:'音频规格',path:'/browse',field:'audio_spec',default:true},
  {id:'libraryGenres',label:'流派',kind:'distribution',unit:'流派',path:'/genres',default:true}
]
export const HOME_DISTRIBUTIONS=HOME_CHARTS.filter(chart=>chart.kind==='distribution')
export function moveDistribution(layout,id,direction){const next=normalizeHomeLayout(layout);moveItem(next.distributionOrder,id,direction);return next}
export function visibleRanks(layout){return layout.rankOrder.filter(id=>layout.rankEnabled.includes(id))}
export function toggleRank(layout,id,enabled){const next=normalizeHomeLayout(layout);if(HOME_RANKS.some(r=>r.id===id))next.rankEnabled=next.rankOrder.filter(key=>key===id?enabled:next.rankEnabled.includes(key));return next}
function orderedIds(value,ids){return [...new Set([...(Array.isArray(value)?value.filter(id=>ids.includes(id)):[]),...ids])]}
function moveItem(order,id,direction){const i=order.indexOf(id),j=i+direction;if(i>=0&&j>=0&&j<order.length)[order[i],order[j]]=[order[j],order[i]]}
export function moveRank(layout,id,direction){const next=normalizeHomeLayout(layout);moveItem(next.rankOrder,id,direction);next.rankEnabled=next.rankOrder.filter(key=>next.rankEnabled.includes(key));return next}
const defaultShelves=['added','played']
export const HOME_ACTIVITY=HOME_SHELVES.map(s=>s.id)
export function normalizeHomeLayout(value){
  const valid=Array.isArray(value?.stats)?[...new Set(value.stats.filter(id=>HOME_STATS.some(s=>s.value===id)))]:[]
  const shelfOrder=orderedIds(value?.shelfOrder,HOME_ACTIVITY)
  const shelves=shelfOrder.filter(id=>Array.isArray(value?.shelves)&&value.shelves.includes(id))
  const rankIds=HOME_RANKS.map(r=>r.id),rankOrder=orderedIds(value?.rankOrder,rankIds)
  const rankEnabled=rankOrder.filter(id=>Array.isArray(value?.rankEnabled)?value.rankEnabled.includes(id):HOME_RANKS.some(r=>r.id===id&&r.default))
  const distributionOrder=orderedIds(value?.distributionOrder,HOME_DISTRIBUTIONS.map(chart=>chart.id))
  return {distributionOrder,shelfOrder,shelves:shelves.length?shelves:shelfOrder.filter(id=>defaultShelves.includes(id)),stats:[...new Set([...valid,...defaults])].slice(0,4),rankOrder,rankEnabled,...Object.fromEntries(HOME_CHARTS.map(chart=>[chart.id,typeof value?.[chart.id]==='boolean'?value[chart.id]:chart.default===true]))}
}
export function toggleHomeShelf(layout,id,enabled){
  const next=normalizeHomeLayout(layout)
  if(!HOME_ACTIVITY.includes(id)||(!enabled&&next.shelves.length===1&&next.shelves.includes(id)))return next
  next.shelves=next.shelfOrder.filter(key=>key===id?enabled:next.shelves.includes(key))
  return next
}
export function moveHomeShelf(layout,id,direction){const next=normalizeHomeLayout(layout);moveItem(next.shelfOrder,id,direction);next.shelves=next.shelfOrder.filter(key=>next.shelves.includes(key));return next}
export function chooseHomeStat(layout,index,id){
  const next=normalizeHomeLayout(layout)
  if(!Number.isInteger(index)||index<0||index>=4||!HOME_STATS.some(s=>s.value===id))return next
  const other=next.stats.indexOf(id)
  if(other!==-1)next.stats[other]=next.stats[index]
  next.stats[index]=id
  return next
}
export function readHomeLayout(storage){try{return normalizeHomeLayout(JSON.parse(storage.getItem(HOME_LAYOUT_KEY)))}catch{return normalizeHomeLayout()}}
export function saveHomeLayout(storage,value){
  const next=normalizeHomeLayout(value)
  try{if(JSON.stringify(next)===JSON.stringify(normalizeHomeLayout()))storage.removeItem(HOME_LAYOUT_KEY);else storage.setItem(HOME_LAYOUT_KEY,JSON.stringify(next));return true}catch{return false}
}

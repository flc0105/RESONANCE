// Home preferences and the explicit region contract. Fixed regions precede optional ones.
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
// The ID is also the HomeView render key. Settings and preview demand are
// declared here; a hidden region contributes no fields, even if its children are enabled.
export const HOME_REGIONS=[
  {id:'stats',label:'顶部统计',fixed:true,settings:'slots',items:HOME_STATS,needs:layout=>({fields:layout.stats.includes('composers')?['composers']:[]})},
  {id:'shelves',label:'专辑分类',fixed:true,settings:'items',items:HOME_SHELVES,order:layout=>layout.shelfOrder,enabled:layout=>layout.shelves,toggle:toggleHomeShelf,move:moveHomeShelf,required:(layout,id)=>layout.shelves.length===1&&layout.shelves.includes(id),description:'选择在首页显示的分类，至少保留一项。',needs:layout=>({fields:layout.shelves})},
  {id:'listening',label:'聆听统计',default:true,settings:'items',items:HOME_RANKS,order:layout=>layout.rankOrder,enabled:visibleRanks,toggle:toggleRank,move:moveRank,description:'累计聆听统计与时间范围随整个区块显示；排行可以单独选择。',needs:layout=>({ranks:['summary',...visibleRanks(layout)]})},
  {id:'calendar',label:HOME_CHARTS[0].label,default:HOME_CHARTS[0].default===true,needs:()=>({calendar:true})},
  {id:'distribution',label:'曲库分布',default:true,settings:'items',items:HOME_DISTRIBUTIONS,order:layout=>layout.distributionOrder,enabled:layout=>layout.distributionOrder.filter(id=>layout[id]),toggle:toggleDistribution,move:moveDistribution,description:'选择要显示的分布卡片，并调整顺序。',hasContent:layout=>HOME_DISTRIBUTIONS.some(chart=>layout[chart.id]),needs:layout=>({fields:layout.distributionOrder.filter(id=>layout[id])})}
]
const fixedRegions=HOME_REGIONS.filter(region=>region.fixed).map(region=>region.id)
const optionalRegions=HOME_REGIONS.filter(region=>!region.fixed).map(region=>region.id)
export function homeRegions(layout){return layout.regionOrder.map(id=>HOME_REGIONS.find(region=>region.id===id))}
export function regionEnabled(layout,region){return !!(region.fixed||layout[region.id])}
export function visibleHomeRegions(layout){return homeRegions(layout).filter(region=>regionEnabled(layout,region)&&(!region.hasContent||region.hasContent(layout)))}
export function homeDataNeeds(layout){
  const needs={fields:[],ranks:[],calendar:false}
  for(const region of visibleHomeRegions(layout)){
    const demand=region.needs(layout)
    needs.fields.push(...(demand.fields||[]));needs.ranks.push(...(demand.ranks||[]));needs.calendar||=!!demand.calendar
  }
  needs.fields=[...new Set(needs.fields)];needs.ranks=[...new Set(needs.ranks)]
  return needs
}
export function toggleHomeRegion(layout,id,enabled){const next=normalizeHomeLayout(layout);if(optionalRegions.includes(id))next[id]=!!enabled;return next}
export function moveHomeRegion(layout,id,direction){const next=normalizeHomeLayout(layout),order=next.regionOrder.slice(fixedRegions.length);moveItem(order,id,direction);next.regionOrder=[...fixedRegions,...order];return next}
export function toggleDistribution(layout,id,enabled){const next=normalizeHomeLayout(layout);if(HOME_DISTRIBUTIONS.some(chart=>chart.id===id))next[id]=!!enabled;return next}
export function normalizeHomeLayout(value){
  const valid=Array.isArray(value?.stats)?[...new Set(value.stats.filter(id=>HOME_STATS.some(s=>s.value===id)))]:[]
  const shelfOrder=orderedIds(value?.shelfOrder,HOME_ACTIVITY)
  const shelves=shelfOrder.filter(id=>Array.isArray(value?.shelves)&&value.shelves.includes(id))
  const rankIds=HOME_RANKS.map(r=>r.id),rankOrder=orderedIds(value?.rankOrder,rankIds)
  const rankEnabled=rankOrder.filter(id=>Array.isArray(value?.rankEnabled)?value.rankEnabled.includes(id):HOME_RANKS.some(r=>r.id===id&&r.default))
  const distributionOrder=orderedIds(value?.distributionOrder,HOME_DISTRIBUTIONS.map(chart=>chart.id))
  return {regionOrder:[...fixedRegions,...orderedIds(value?.regionOrder,optionalRegions)],...Object.fromEntries(HOME_REGIONS.filter(region=>!region.fixed).map(region=>[region.id,typeof value?.[region.id]==='boolean'?value[region.id]:region.default===true])),distributionOrder,shelfOrder,shelves:shelves.length?shelves:shelfOrder.filter(id=>defaultShelves.includes(id)),stats:[...new Set([...valid,...defaults])].slice(0,4),rankOrder,rankEnabled,...Object.fromEntries(HOME_DISTRIBUTIONS.map(chart=>[chart.id,typeof value?.[chart.id]==='boolean'?value[chart.id]:chart.default===true]))}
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

import {computed,nextTick,onBeforeUnmount,ref,watch} from 'vue'
import {onBeforeRouteLeave,onBeforeRouteUpdate} from 'vue-router'
import {api,query} from '../../core/http/api.js'
import {fetchLibraryPages} from '../library/library-position.js'
import {searchKinds,searchPreviews,searchPageSize,searchCategory,searchKeyword,emptySearchGroups,searchPositionKey} from './global-search.js'

export function useSearchPage({route,router,l,p,cache}){
const view=ref(null),groups=ref(emptySearchGroups()),playingAll=ref(false)
const keyword=computed(()=>searchKeyword(route.query.q)),category=computed(()=>searchCategory(route.query.type))
const labels={artists:'艺术家',albums:'专辑',tracks:'曲目'},units={artists:'位艺术家',albums:'张专辑',tracks:'首曲目'}
const tabs=['all',...searchKinds],visibleKinds=computed(()=>category.value==='all'?searchKinds:[category.value])
const visibleGroups=computed(()=>visibleKinds.value.filter(kind=>category.value!=='all'||!groups.value[kind].loaded||groups.value[kind].total||groups.value[kind].error))
const noResults=computed(()=>searchKinds.every(kind=>groups.value[kind].loaded&&!groups.value[kind].error&&!groups.value[kind].total))
const summary=computed(()=>searchKinds.map(kind=>groups.value[kind].loaded?`${groups.value[kind].total} ${units[kind]}`:null).filter(Boolean).join(' · '))
const pane=()=>view.value?.closest('.main')
let active=null,disposed=false
const current=ctx=>!disposed&&active===ctx&&!ctx.controller.signal.aborted&&ctx.epoch===cache.epoch&&route.path==='/search'&&ctx.keyword===keyword.value&&ctx.category===category.value&&ctx.revision===l.revision
function remember(){
 if(!active||active.epoch!==cache.epoch||!active.keyword)return
 cache.remember(active.keyword,active.revision,groups.value)
 const top=pane()?.scrollTop
 if(active.restored&&Number.isFinite(top))cache.positions.remember(searchPositionKey(active.keyword,active.category),top,active.category==='all'?0:groups.value[active.category].items.length)
}
onBeforeRouteLeave(remember)
onBeforeRouteUpdate((to,from)=>{if(to.fullPath!==from.fullPath)remember()})
onBeforeUnmount(()=>{disposed=true;active?.controller.abort()})
function page(kind,ctx,offset,limit){return api('/search?'+query({q:ctx.keyword,type:kind,offset,limit}),'GET',undefined,ctx.controller.signal)}
async function loadGroup(kind,target,ctx=active){
 if(!ctx||!current(ctx)||!ctx.keyword)return
 const group=groups.value[kind]
 if(group.busy)return
 if(group.loaded&&(group.items.length>=target||group.items.length>=group.total)&&!group.error)return
 group.busy=true;group.error='';group.requested=target
 try{
  const result=await fetchLibraryPages((offset,limit)=>page(kind,ctx,offset,limit),{
   offset:group.items.length,count:Math.max(1,target-group.items.length),pageSize:searchPageSize,isCurrent:()=>current(ctx)})
  if(!current(ctx)||!result)return
  group.items=[...group.items,...result.items];group.total=result.total;group.loaded=true
 }catch(e){if(current(ctx))group.error=e.message||String(e)}
 finally{if(current(ctx))group.busy=false}
}
async function activate(){
 if(route.path!=='/search')return
 // A revision change on the same page also preserves the visible position.
 if(active&&active.keyword===keyword.value&&active.category===category.value&&active.revision!==l.revision)remember()
 active?.controller.abort();playingAll.value=false
 const ctx={keyword:keyword.value,category:category.value,revision:l.revision,epoch:cache.epoch,controller:new AbortController(),restored:false}
 active=ctx
 const saved=cache.get(ctx.keyword),position=cache.positions.get(searchPositionKey(ctx.keyword,ctx.category))
 groups.value=emptySearchGroups()
 if(saved?.revision===ctx.revision){for(const kind of searchKinds)groups.value[kind]={...saved.groups[kind],items:[...saved.groups[kind].items],busy:false}}
 if(!ctx.keyword){ctx.restored=true;return}
 const requests=searchKinds.map(kind=>{
  const group=groups.value[kind],selected=ctx.category===kind
  const target=selected?Math.max(searchPageSize,position.count,saved?.groups[kind].items.length||0):searchPreviews[kind]
  // Preserve an explicit failure for retry; resume requests interrupted by navigation.
  return group.error?Promise.resolve():loadGroup(kind,target,ctx)
 })
 await Promise.all(ctx.category==='all'?requests:[requests[searchKinds.indexOf(ctx.category)]])
 await nextTick()
 if(!current(ctx))return
 if(pane())pane().scrollTop=position.top
 ctx.restored=true
}
watch(()=>[route.path,keyword.value,category.value,l.revision],activate,{immediate:true})
function choose(kind){router.push({path:'/search',query:{q:keyword.value||undefined,type:kind==='all'?undefined:kind}})}
const displayed=computed(()=>Object.fromEntries(searchKinds.map(kind=>[kind,category.value==='all'?groups.value[kind].items.slice(0,searchPreviews[kind]):groups.value[kind].items])))
function displayItems(kind){return displayed.value[kind]}
function more(kind){const group=groups.value[kind];return loadGroup(kind,group.items.length+searchPageSize)}
function retry(kind){return loadGroup(kind,groups.value[kind].requested||searchPreviews[kind])}
async function playAll(){
 const ctx=active,group=groups.value.tracks;if(!ctx||!current(ctx)||playingAll.value||!group.total)return
 playingAll.value=true
 try{
  const result=group.loaded&&group.items.length===group.total?{items:group.items}:await fetchLibraryPages((offset,limit)=>page('tracks',ctx,offset,limit),{count:Infinity,pageSize:500,isCurrent:()=>current(ctx)})
  if(current(ctx)&&result?.items.length)p.playList(result.items,0,false)
 }catch(e){if(current(ctx))l.fail(e)}finally{if(current(ctx))playingAll.value=false}
}
return {view,groups,playingAll,keyword,category,labels,units,tabs,visibleKinds,visibleGroups,noResults,summary,choose,displayItems,more,retry,playAll,remember}
}

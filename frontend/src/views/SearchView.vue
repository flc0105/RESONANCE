<script setup>
import {computed,inject,nextTick,onBeforeUnmount,ref,watch} from 'vue'
import {useRoute,useRouter,onBeforeRouteLeave,onBeforeRouteUpdate} from 'vue-router'
import {ChevronRight,Play,Search} from 'lucide-vue-next'
import {api,query} from '../api'
import {useLibrary} from '../stores/library'
import {usePlayer} from '../stores/player'
import {fetchLibraryPages} from '../library-position.js'
import {searchCacheKey,searchKinds,searchPreviews,searchPageSize,searchCategory,searchKeyword,emptySearchGroups,searchPositionKey} from '../global-search.js'
import ArtistCard from '../components/ArtistCard.vue'
import AlbumCard from '../components/AlbumCard.vue'
import TrackTable from '../components/TrackTable.vue'

const route=useRoute(),router=useRouter(),l=useLibrary(),p=usePlayer(),cache=inject(searchCacheKey)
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
</script>
<template>
 <section ref="view" class="view runtime-view global-search-view">
  <div class="section-head search-heading"><div><div class="eyebrow">SEARCH</div><h1>搜索结果</h1><p v-if="keyword">“{{keyword}}”<template v-if="summary"> · {{summary}}</template></p></div></div>
  <div class="filters search-categories" aria-label="搜索分类">
   <button v-for="kind in tabs" :key="kind" type="button" class="filter" :class="{active:category===kind}" :aria-pressed="category===kind" @click="choose(kind)">{{kind==='all'?'全部':labels[kind]}}<b v-if="kind!=='all'&&groups[kind].loaded">{{groups[kind].total}}</b></button>
  </div>
  <div v-if="!keyword||noResults" class="panel empty-state search-empty"><Search :size="34"/><h2>{{keyword?'未找到匹配结果':'搜索音乐库'}}</h2><p>{{keyword?'尝试其他曲名、专辑或艺术家名称。':'在顶部输入曲名、专辑或艺术家名称。'}}</p></div>
  <template v-else>
   <section v-for="kind in visibleGroups" :key="kind" class="search-result-group" :aria-busy="groups[kind].busy">
    <div class="section-title search-group-title"><h2>{{labels[kind]}} <span v-if="groups[kind].loaded" class="track-heading-count">{{groups[kind].total}}</span></h2>
     <button v-if="category==='all'&&groups[kind].total>0" class="search-more-link" type="button" @click="choose(kind)">查看全部<ChevronRight class="ic"/></button>
     <button v-else-if="category==='tracks'&&groups[kind].total" type="button" class="btn primary" :disabled="playingAll||groups[kind].busy" @click="playAll"><Play class="ic"/>{{playingAll?'正在准备…':'播放全部'}}</button>
    </div>
    <div v-if="kind==='artists'&&displayItems(kind).length" class="album-grid search-artist-grid"><ArtistCard v-for="a in displayItems(kind)" :key="a.id" :artist="a" scope="all" @changed="l.revision++"/></div>
    <div v-else-if="kind==='albums'&&displayItems(kind).length" class="album-grid"><AlbumCard v-for="a in displayItems(kind)" :key="a.id" :album="a"/></div>
    <TrackTable v-else-if="kind==='tracks'&&displayItems(kind).length" :items="displayItems(kind)"/>
    <div v-if="groups[kind].error" class="notice error-text" role="alert">{{groups[kind].error}} <button class="btn" type="button" @click="retry(kind)">重试</button></div>
    <div v-else-if="!groups[kind].loaded||groups[kind].busy" class="search-loading" role="status">
     <div v-if="!groups[kind].items.length&&kind!=='tracks'" class="album-grid" :class="{'search-artist-grid':kind==='artists'}" aria-hidden="true"><div v-for="i in 3" :key="i" class="search-skeleton" :class="{'avatar-skeleton':kind==='artists'}"/></div>
     <span class="muted small">正在搜索…</span>
    </div>
    <div v-else-if="!groups[kind].total" class="empty-state">未找到匹配{{labels[kind]}}</div>
    <button v-if="category!=='all'&&groups[kind].items.length<groups[kind].total&&!groups[kind].busy&&!groups[kind].error" type="button" class="btn load-more" @click="more(kind)">加载更多 · {{groups[kind].items.length}} / {{groups[kind].total}}</button>
   </section>
  </template>
 </section>
</template>
<style scoped>
.search-heading{margin-bottom:16px}.search-heading p{overflow-wrap:anywhere}
.search-categories{margin-top:0;flex-wrap:wrap;overflow:visible;gap:6px}
.search-categories .filter{background:transparent;font:inherit;font-size:12px;cursor:pointer}
.search-categories .filter b{display:inline}
.search-categories .filter.active{background:var(--surface2,var(--surface));border-color:var(--line2);color:var(--text)}
.search-categories .filter:focus-visible,.search-more-link:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.search-result-group{min-width:0;margin-top:24px;padding-top:20px;border-top:1px solid var(--line)}
.search-result-group:first-of-type{padding-top:0;border-top:0}
.search-group-title{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:14px}
.search-group-title h2{display:flex;align-items:baseline;gap:8px;min-width:0}
.search-more-link{display:inline-flex;align-items:center;gap:4px;background:none;border:0;padding:5px 0;color:var(--muted);font:inherit;font-size:12px;cursor:pointer;white-space:nowrap}
.search-more-link:hover{color:var(--text)}.search-more-link .ic{width:14px;height:14px}
/* Desktop uses the ordinary album grid; mobile artists use compact rows in every category. */
.search-artist-grid :deep(.artist-card){border:0;background:transparent;padding:0;border-radius:0}
.search-skeleton{aspect-ratio:1;background:var(--surface2,var(--surface));border-radius:5px;min-width:0}
.avatar-skeleton{border-radius:50%;max-width:145px;width:100%;justify-self:center}
.search-loading{display:grid;gap:10px;margin-top:12px}.search-empty{margin-top:22px}
@media(max-width:740px){
 .search-result-group{margin-top:18px;padding-top:16px}.search-categories{gap:3px}.search-categories .filter{padding:6px 8px}
 .search-artist-grid{grid-template-columns:minmax(0,1fr);gap:12px}
 .search-artist-grid :deep(.artist-card){display:grid;grid-template-columns:64px minmax(0,1fr);grid-template-rows:1fr 1fr;column-gap:12px;row-gap:3px;min-width:0;text-align:left}
 .search-artist-grid :deep(.artist-avatar){grid-column:1;grid-row:1/3;width:64px;max-width:64px;margin:0;align-self:center}
 .search-artist-grid :deep(.artist-card h2){grid-column:2;grid-row:1;align-self:end;margin:0;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
 .search-artist-grid :deep(.artist-card p){grid-column:2;grid-row:2;align-self:start;margin:0;min-width:0}
 .search-artist-grid .avatar-skeleton{width:64px;max-width:64px;justify-self:start}
}
</style>

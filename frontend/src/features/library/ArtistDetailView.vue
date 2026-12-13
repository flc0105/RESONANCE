<script setup>
import ArtistMergePreview from './components/ArtistMergePreview.vue'
import ArtistCredit from './components/ArtistCredit.vue'
import {ref,computed,watch,nextTick,onBeforeUnmount} from 'vue'
import {useRoute,useRouter,onBeforeRouteLeave,onBeforeRouteUpdate} from 'vue-router'
import {ChevronRight,Play,Pause,Star,StarOff,ListMusic,Tags,Plus,X,Layers} from 'lucide-vue-next'
import {api,query,time} from '../../core/http/api'
import {useLibrary} from './library'
import {usePlayer} from '../playback/player'
import {getWorkspace} from '../../app/workspace'
import {libraryPositions,fetchLibraryPages} from './library-position.js'
import {browserStorage,readListFilters,saveListFilters} from '../../app/session/session-state.js'
import ArtistActions from './components/ArtistActions.vue'
import AlbumCard from './components/AlbumCard.vue'
import Cover from './components/Cover.vue'
import ArtistHero from './components/ArtistHero.vue'
import UiSelect from '../../shared/ui/UiSelect.vue'
import UiDialog from '../../shared/ui/UiDialog.vue'
import TrackCollectionActions from '../collections/components/TrackCollectionActions.vue'

import {ReleaseType} from '../metadata/metadata-fields.js'

const route=useRoute(),router=useRouter(),l=useLibrary(),p=usePlayer(),workspace=getWorkspace()
const view=ref(null),detail=ref(null),error=ref(''),loading=ref(false),playingAll=ref(false),sort=ref('desc'),photoFailed=ref(false)
const storage=browserStorage()
const composer=computed(()=>route.meta?.personRole==='composer')
const peoplePath=computed(()=>composer.value?'/composers':'/artists')
const trackFilter=computed(()=>composer.value?'composer_id':'artist_id')
const personLabel=computed(()=>composer.value?'作曲家':'艺术家')
watch(()=>route.fullPath,()=>{const saved=readListFilters(storage,peoplePath.value+'/'+route.params.id);sort.value=['asc','name'].includes(saved.sort)?saved.sort:'desc'},{immediate:true})
function setSort(value){sort.value=value;saveListFilters(storage,peoplePath.value+'/'+route.params.id,{sort:value==='desc'?'':value})}
let serial=0,controller,readyPath=null,disposed=false
const artist=computed(()=>detail.value?.artist)
const listLink=computed(()=>({path:peoplePath.value,query:!composer.value&&route.query.scope==='all'&&readListFilters(storage,'/artists').scope!=='all'?{scope:'all'}:{}}))
const trackLink=computed(()=>({path:'/tracks',query:{[trackFilter.value]:route.params.id}}))
const favoriteLink=computed(()=>({path:'/tracks',query:{[trackFilter.value]:route.params.id,favorite:'1'}}))
const photo=computed(()=>artist.value?.photo&&!photoFailed.value?workspace.cover(artist.value.photo):'')
const background=computed(()=>photo.value||(artist.value?.cover?workspace.cover(artist.value.cover):''))
function sortAlbums(rows){return [...(rows||[])].sort((a,b)=>{
  const name=String(a.album||'').localeCompare(String(b.album||''),undefined,{numeric:true,sensitivity:'base'})
  if(sort.value==='name')return name
  if(Boolean(a.year)!==Boolean(b.year))return a.year?-1:1
  return (sort.value==='asc'?1:-1)*String(a.year||'').localeCompare(String(b.year||''),undefined,{numeric:true})||name
})}
const primary=computed(()=>sortAlbums(detail.value?.primary)),appearances=computed(()=>sortAlbums(detail.value?.appearances))
const groupByReleaseType=ref(false)
const releaseGroups=computed(()=>{
  if(composer.value)return []
  const groups=new Map([ReleaseType.ALBUM,ReleaseType.EP,ReleaseType.SINGLE,ReleaseType.COMPILATION,''].map(type=>[type,[]]))
  for(const album of primary.value)(groups.get(album.release_type)||groups.get('')).push(album)
  return [...groups].filter(([,albums])=>albums.length).map(([type,albums])=>({type,albums}))
})
const canGroupByReleaseType=computed(()=>releaseGroups.value.length>1)
watch([peoplePath,()=>route.params.id],()=>{groupByReleaseType.value=false})
watch(detail,value=>{if(value&&!canGroupByReleaseType.value)groupByReleaseType.value=false})
const favorites=computed(()=>detail.value?.favorites||[])
function remember(path){const pane=view.value?.closest('.main');if(pane&&readyPath===path)libraryPositions.remember(path,pane.scrollTop,0)}
onBeforeRouteLeave((to,from)=>remember(from.fullPath))
onBeforeRouteUpdate((to,from)=>{if(to.fullPath!==from.fullPath)remember(from.fullPath)})
onBeforeUnmount(()=>{disposed=true;serial++;controller?.abort()})
async function load(){
  const path=route.fullPath,id=String(route.params.id),request=++serial
  const current=()=>request===serial&&route.fullPath===path
  controller?.abort();controller=new AbortController()
  if(readyPath===path)remember(path)
  if(String(artist.value?.id)!==id||readyPath!==path){detail.value=null;readyPath=null}
  loading.value=true;error.value=''
  try{
    const result=await api(peoplePath.value+'/'+encodeURIComponent(id),'GET',undefined,controller.signal)
    if(!current())return
    photoFailed.value=false
    detail.value=result;loading.value=false
    await nextTick();if(!current())return
    const pane=view.value?.closest('.main');if(pane)pane.scrollTop=libraryPositions.get(path).top
    readyPath=path
  }catch(e){if(current()&&e.name!=='AbortError')error.value=e.message}
  finally{if(current())loading.value=false}
}
watch([()=>route.fullPath,()=>l.revision,()=>l.collectionRevision],()=>load(),{immediate:true})
async function playArtist(){
  if(playingAll.value||!artist.value?.count)return
  const id=artist.value.id,path=route.fullPath;playingAll.value=true
  try{
    const result=await fetchLibraryPages((offset,limit)=>api('/tracks?'+query({[trackFilter.value]:id,limit,offset})),{count:Infinity,pageSize:1000,isCurrent:()=>!disposed&&route.fullPath===path})
    if(result?.items.length)p.playList(result.items)
  }catch(e){l.fail(e)}finally{playingAll.value=false}
}
function playFavorite(i){p.playTrack(favorites.value,i)}
const aliasOpen=ref(false),aliasDraft=ref([]),aliasInput=ref(''),aliasBusy=ref(false),aliasError=ref(''),aliasMerges=ref([]),aliasMergePlan=ref(null),aliasChoices=ref({})
watch(()=>route.params.id,()=>{aliasOpen.value=false;aliasError.value='';aliasInput.value='';aliasDraft.value=[];aliasMerges.value=[];aliasMergePlan.value=null;aliasChoices.value={}})
function artistAction(key,select){
  if(key!=='aliases')return select(key)
  aliasDraft.value=[...(artist.value?.aliases||[])];aliasInput.value='';aliasError.value='';aliasMerges.value=[];aliasMergePlan.value=null;aliasChoices.value={};aliasOpen.value=true
}
function addAlias(){
  const value=aliasInput.value.trim()
  if(!value||value===artist.value?.name||aliasDraft.value.includes(value))return
  aliasDraft.value.push(value);aliasInput.value='';aliasError.value='';aliasMerges.value=[];aliasMergePlan.value=null;aliasChoices.value={}
}
function removeAlias(i){aliasDraft.value.splice(i,1);aliasMerges.value=[];aliasMergePlan.value=null;aliasChoices.value={};aliasError.value=''}
async function saveAliases(){
  if(aliasBusy.value||l.scan?.running||!artist.value)return
  const id=artist.value.id
  if(aliasInput.value.trim()){
    const value=aliasInput.value.trim()
    if(value===artist.value.name){aliasError.value='别名不能与艺术家名称相同';return}
    addAlias()
  }
  aliasBusy.value=true;aliasError.value=''
  try{
    const data={aliases:[...aliasDraft.value]}
    if(aliasMergePlan.value)data.confirmed_merges={signature:aliasMergePlan.value.signature,choices:aliasChoices.value}
    const result=await api('/artists/'+encodeURIComponent(id)+'/aliases','PUT',data)
    if(result.merge_required){
      if(!disposed&&String(route.params.id)===String(id)&&artist.value?.id===id){aliasMerges.value=result.merge_required;aliasMergePlan.value=result.merge_plan;aliasChoices.value={}}
      return
    }
    if(!disposed&&String(route.params.id)===String(id)&&artist.value?.id===id){
      artist.value.aliases=result.aliases;aliasOpen.value=false;aliasMerges.value=[];aliasMergePlan.value=null;aliasChoices.value={}
      if(!result.active)await router.replace(listLink.value)
    }
    l.notify('别名已保存')
    try{await l.refresh()}catch(e){l.revision++;l.fail(e)}
  }catch(e){if(!disposed&&artist.value?.id===id)aliasError.value=e.message}
  finally{aliasBusy.value=false}
}
</script>
<template>
<section ref="view" id="artist" class="view runtime-view artist-detail">
  <div class="breadcrumb"><RouterLink :to="listLink">{{personLabel}}</RouterLink><ChevronRight class="ic"/><span>{{artist?.name||personLabel+'详情'}}</span></div>
  <template v-if="detail">
    <ArtistActions :key="peoplePath+'/'+artist.id" :artist="artist" :role="composer?'composer':'artist'" @changed="l.revision++" v-slot="{actions,select,busy}">
      <ArtistHero :artist="artist" :photo="photo" :background="background" :actions="[...actions,{key:'aliases',label:'管理别名',icon:Tags,disabled:aliasBusy||l.scan?.running}]" :busy="busy" @select="key=>artistAction(key,select)" @photo-error="photoFailed=true" @saved="artist.presentation=$event">
      <header class="identity">
        <div class="identity-copy"><div class="eyebrow">{{composer?'COMPOSER':'ARTIST'}}</div><h1>{{artist.name}}</h1><div class="summary"><span>{{primary.length}} 张{{composer?'收录专辑':'主创专辑'}}</span><i/><span>{{artist.count}} 首曲目</span><i/><span>{{detail.favorite_count}} 首收藏</span></div></div>
        <div class="identity-actions">
          <button type="button" class="btn primary" :disabled="playingAll||!artist.count" @click="playArtist"><Play class="ic"/>播放{{personLabel}}</button>
          <button type="button" class="btn" :disabled="busy" :aria-pressed="artist.pinned" @click="select('pin')"><component :is="artist.pinned?StarOff:Star" class="ic"/>{{artist.pinned?'取消置顶':'置顶'}}</button>
          <RouterLink class="btn" :to="trackLink"><ListMusic class="ic"/>查看全部曲目<ChevronRight class="ic"/></RouterLink>
        </div>
      </header>
      </ArtistHero>
    </ArtistActions>
    <section class="artist-section" aria-labelledby="primary-albums-heading">
      <div class="section-title"><h2 id="primary-albums-heading">{{composer?'收录专辑':'主创专辑'}} <span class="count">{{primary.length}} 张</span></h2><div class="artist-album-actions"><button v-if="canGroupByReleaseType" type="button" class="icon-btn artist-group-toggle" :aria-pressed="groupByReleaseType" aria-label="按发行类别分组" title="按发行类别分组" @click="groupByReleaseType=!groupByReleaseType"><Layers class="ic"/></button><UiSelect :model-value="sort" :options="[{value:'desc',label:'发行时间降序'},{value:'asc',label:'发行时间升序'},{value:'name',label:'专辑名称'}]" @update:model-value="setSort" compact class="artist-sort" aria-label="专辑排序"/></div></div>
      <template v-if="groupByReleaseType&&canGroupByReleaseType">
        <div v-for="group in releaseGroups" :key="group.type" class="artist-release-group">
          <h3>{{group.type||'未分类'}} <span class="count">{{group.albums.length}} 张</span></h3>
          <div class="album-grid artist-albums"><AlbumCard v-for="album in group.albums" :key="album.id" :album="album"/></div>
        </div>
      </template>
      <div v-else-if="primary.length" class="album-grid artist-albums"><AlbumCard v-for="album in primary" :key="album.id" :album="album"/></div><p v-else class="artist-empty">暂无{{composer?'收录专辑':'主创专辑'}}</p>
    </section>
    <section class="artist-section" aria-labelledby="artist-favorites-heading">
      <div class="section-title"><h2 id="artist-favorites-heading">收藏曲目 <span class="count">{{detail.favorite_count}} 首</span></h2><RouterLink class="artist-link" :to="favoriteLink">查看全部收藏<ChevronRight class="ic"/></RouterLink></div>
      <div v-if="favorites.length" class="favorite-grid"><article v-for="(track,i) in favorites" :key="track.id" class="favorite-card"><button type="button" class="mini-art" :aria-label="'播放 '+track.title" @click="playFavorite(i)"><Cover :cover="track.cover"/><span class="play-overlay" :class="{active:p.current?.id===track.id&&p.playing}"><component :is="p.current?.id===track.id&&p.playing?Pause:Play" class="ic"/></span></button><div class="favorite-copy plain-button" @click="playFavorite(i)"><button type="button" class="artist-credit-title" @click.stop="playFavorite(i)"><strong :title="track.title">{{track.title}}</strong></button><small :title="track.artist+' · '+track.album"><ArtistCredit :track="track"/> · {{track.album}}</small></div><span class="duration">{{time(track.duration)}}</span><TrackCollectionActions :track="track" compact/></article></div><p v-else class="artist-empty">暂无收藏曲目</p>
    </section>
    <section v-if="!composer" class="artist-section" aria-labelledby="appearances-heading">
      <div class="section-title"><h2 id="appearances-heading">参与专辑 <span class="count">{{appearances.length}} 张</span></h2></div>
      <div v-if="appearances.length" class="album-grid artist-albums"><AlbumCard v-for="album in appearances" :key="album.id" :album="album"/></div><p v-else class="artist-empty">暂无参与专辑</p>
    </section>
    <div class="track-entry"><RouterLink class="btn" :to="trackLink"><ListMusic class="ic"/>查看全部曲目<ChevronRight class="ic"/></RouterLink></div>
  </template>
  <UiDialog v-if="artist" v-model="aliasOpen" title="管理别名" :description="artist.name" :busy="aliasBusy">
    <div class="alias-editor">
      <div v-if="aliasDraft.length" class="alias-list">
        <div v-for="(alias,i) in aliasDraft" :key="alias" class="alias-chip"><span>{{alias}}</span><button type="button" class="icon-btn" :aria-label="'移除 '+alias" :disabled="aliasBusy" @click="removeAlias(i)"><X class="ic"/></button></div>
      </div>
      <div class="alias-entry"><input v-model="aliasInput" data-autofocus class="field" aria-label="别名" placeholder="输入别名" :disabled="aliasBusy" @input="aliasMerges=[];aliasMergePlan=null;aliasChoices={};aliasError=''" @keydown.enter.prevent="addAlias"><button type="button" class="btn" :disabled="aliasBusy||!aliasInput.trim()||aliasInput.trim()===artist.name||aliasDraft.includes(aliasInput.trim())" @click="addAlias"><Plus class="ic"/>添加</button></div>
      <p class="alias-hint">别名用于艺术家归类及搜索。</p>
      <ArtistMergePreview v-if="aliasMergePlan" :plan="aliasMergePlan" v-model:choices="aliasChoices" :busy="aliasBusy"/>
      <p v-if="aliasMerges.length" class="alias-hint alias-merge" role="status">{{aliasMerges.join('、')}} 已是独立艺术家。确认后将其归并到 {{artist.name}}。</p>
      <p v-if="aliasError" class="error-text" role="alert">{{aliasError}}</p>
    </div>
    <template #footer><button type="button" class="btn" :disabled="aliasBusy" @click="aliasOpen=false">取消</button><button type="button" class="btn primary" :disabled="aliasBusy||l.scan?.running" @click="saveAliases">{{aliasMerges.length?'确认归并':'保存'}}</button></template>
  </UiDialog>
  <div v-if="error" class="notice error-text">{{error}} <button type="button" class="btn" @click="load">重试</button></div>
  <div v-else-if="loading&&!detail" class="empty-state">正在加载…</div>
</section>
</template>
<style scoped>
.alias-editor{display:grid;gap:12px;min-width:0}.alias-list{display:flex;flex-wrap:wrap;gap:8px;max-height:36dvh;overflow:auto}.alias-chip{display:inline-flex;align-items:center;gap:4px;max-width:100%;padding:3px 4px 3px 10px;border:1px solid var(--line);border-radius:6px;background:var(--surface2);font-size:13px}.alias-chip span{min-width:0;overflow-wrap:anywhere}.alias-chip .icon-btn{width:26px;height:26px;flex:none}.alias-chip .ic{width:14px;height:14px}.alias-entry{display:flex;align-items:center;gap:8px}.alias-entry .field{flex:1;min-width:0;width:0}.alias-entry .btn{flex:none}.alias-hint{color:var(--muted);font-size:12px;line-height:1.5}.alias-merge{overflow-wrap:anywhere}

.artist-detail{max-width:1040px;container-type:inline-size}
.artist-detail .breadcrumb{margin-bottom:16px;min-width:0}.breadcrumb span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.identity{display:flex;align-items:flex-end;justify-content:space-between;gap:18px;margin:19px 0 30px;min-width:0}.identity-copy{min-width:0}.identity h1{font-size:clamp(35px,5vw,54px);font-weight:680;letter-spacing:-.045em;line-height:1.08;margin:4px 0 9px;overflow-wrap:anywhere}.identity .summary{display:flex;align-items:center;gap:10px;color:var(--muted);font-size:12px;flex-wrap:wrap}.summary i{width:3px;height:3px;border-radius:50%;background:var(--dim);display:inline-block}.identity-actions{display:flex;flex-wrap:wrap;gap:7px;justify-content:flex-end;padding-bottom:3px;flex:none}.identity-actions .btn{white-space:nowrap}.identity-actions .btn[aria-pressed=true]{color:var(--accent)}
.artist-section{margin-top:31px}.artist-section .section-title{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px}.artist-section h2{font-size:20px;letter-spacing:-.025em;font-weight:620;display:flex;align-items:baseline;gap:9px}.count{font-size:12px;font-weight:400;color:var(--muted);white-space:nowrap}.artist-sort{max-width:160px;width:auto;font-size:12px;padding:7px 9px;min-height:32px}.artist-link{color:var(--accent);display:inline-flex;align-items:center;gap:5px;font-size:12px;padding:5px 0;white-space:nowrap}.artist-link .ic{width:14px;height:14px}
.artist-album-actions{display:flex;align-items:center;gap:4px;min-width:0}.artist-group-toggle{width:32px;height:32px;flex:none}.artist-group-toggle[aria-pressed=true]{color:var(--accent);background:var(--surface2)}.artist-release-group+.artist-release-group{margin-top:24px}.artist-release-group h3{font-size:14px;font-weight:620;display:flex;align-items:baseline;gap:8px;margin:0 0 12px}
.artist-albums{grid-template-columns:repeat(5,minmax(0,1fr));gap:25px 18px}.favorite-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px 14px}.favorite-card{display:flex;align-items:center;gap:12px;background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:9px 11px;min-width:0}.favorite-card:hover{border-color:var(--line2)}.mini-art{width:58px;height:58px;border-radius:5px;overflow:hidden;position:relative;flex:none;background:var(--surface2);padding:0;border:0;cursor:pointer}.mini-art :deep(.art){width:100%;height:100%;object-fit:cover}.play-overlay{position:absolute;inset:0;display:grid;place-items:center;background:#0007;color:#fff;opacity:0}.mini-art:hover .play-overlay,.mini-art:focus-visible .play-overlay,.play-overlay.active{opacity:1}.favorite-copy{min-width:0;flex:1;text-align:left}.favorite-copy strong,.favorite-copy small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.favorite-copy strong{font-weight:620;font-size:13px}.favorite-copy small{font-size:11px;color:var(--muted);margin-top:4px}.favorite-card .duration{font-size:11px;color:var(--dim);font-variant-numeric:tabular-nums;white-space:nowrap}.favorite-card :deep(.track-collection-actions){flex:none}.track-entry{margin-top:30px;border-top:1px solid var(--line);padding-top:17px;display:flex;justify-content:flex-end}.artist-empty{color:var(--muted);font-size:13px;padding:14px 0}
@container(max-width:820px){.identity{align-items:flex-start;flex-direction:column;gap:13px}.identity-actions{justify-content:flex-start;flex:auto}.artist-albums{grid-template-columns:repeat(4,minmax(0,1fr))}}
@container(max-width:610px){.artist-albums{grid-template-columns:repeat(2,minmax(0,1fr));gap:20px 14px}.favorite-grid{grid-template-columns:1fr;gap:7px}.identity h1{font-size:39px}.identity .summary{font-size:11px}.artist-section{margin-top:25px}.artist-section h2{font-size:17px}.mini-art{width:49px;height:49px}.favorite-card{padding:8px 9px;gap:9px}.favorite-card :deep(.icon-btn){width:28px;height:28px}.track-entry .btn{width:100%}}
@media(max-width:740px){
 .identity{align-items:stretch;gap:12px}
 .identity-actions{width:100%;display:flex;flex-wrap:wrap;justify-content:flex-start!important;gap:5px;padding:0}
 .identity-actions .btn{flex:0 1 auto;gap:4px;padding:6px 7px;font-size:11px;min-height:32px}
 .identity-actions .ic{width:14px;height:14px;flex:none}
 .identity-actions .btn:last-child>.ic:last-child{width:12px}
 .artist-sort{max-width:160px}
}
</style>

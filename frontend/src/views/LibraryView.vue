<script setup>
import {ref,computed,watch,nextTick,onBeforeUnmount} from 'vue';import {useRoute,useRouter,onBeforeRouteLeave,onBeforeRouteUpdate} from 'vue-router';import {Play,ListPlus,Plus,ChevronRight,Disc3,Database,Search,X,FileAudio,Download,Puzzle} from 'lucide-vue-next';import {api,query,quality,time} from '../api';import {usePlayer} from '../stores/player';import {useLibrary} from '../stores/library';import Cover from '../components/Cover.vue';import TrackTable from '../components/TrackTable.vue';import UiActionMenu from '../components/ui/UiActionMenu.vue';import TrackFilterMenu from '../components/ui/TrackFilterMenu.vue';import {libraryPositions,fetchLibraryPages} from '../library-position.js'
import {getWorkspace} from '../workspace'
import ArtistCard from '../components/ArtistCard.vue'
import AlbumCard from '../components/AlbumCard.vue'
import {useExtensions} from '../extensions/host.js'
const extensions=useExtensions()
const albumExtensionActions=computed(()=>extensions?.actions('album.actions')||[])
const route=useRoute(),router=useRouter(),p=usePlayer(),l=useLibrary(),downloads=getWorkspace().downloads?.useActions();const items=ref([]),total=ref(0),busy=ref(false),err=ref(''),filter=ref(''),artistName=ref('');let serial=0,readyPath=null;const view=ref(null)
const mode=computed(()=>route.path.startsWith('/albums/')?'album':route.path.slice(1));const trackListing=computed(()=>mode.value==='tracks'||mode.value==='favorites');const albumHeader=ref(null);const album=computed(()=>albumHeader.value||items.value[0]);const heading=computed(()=>({albums:'专辑',artists:'艺术家',sources:'音源分类',tracks:'曲目',album:'专辑',favorites:'我的收藏'})[mode.value]);const headingEnglish=computed(()=>({albums:'ALBUM',artists:'ARTIST',sources:'SOURCE',tracks:'TRACK',favorites:'FAVORITES'})[mode.value]);const headingUnit=computed(()=>({albums:'张',artists:'位',sources:'类',tracks:'首',favorites:'首'})[mode.value]);const q=computed(()=>String(route.query.q||''));const cap=100;const favoriteOnly=computed(()=>mode.value==='favorites'||route.query.favorite==='1');const sort=computed(()=>String(route.query.sort||''));const sortOptions=[{value:'',label:'默认排序'},{value:'plays',label:'播放次数降序'}];const albumSortOptions=[{value:'',label:'艺术家名称'},{value:'album',label:'专辑名称'},{value:'recent',label:'最近添加时间'}];function setFilter(key,value){router.replace({path:route.path,query:{...route.query,[key]:value||undefined}})}
function scrollPane(){return view.value?.closest('.main')}
function remember(path){const pane=scrollPane();if(pane&&readyPath===path)libraryPositions.remember(path,pane.scrollTop,items.value.length)}
onBeforeRouteLeave((to,from)=>remember(from.fullPath))
onBeforeRouteUpdate((to,from)=>{if(to.fullPath!==from.fullPath)remember(from.fullPath)})
onBeforeUnmount(()=>{serial++})
async function load(more=false){
 const key=route.fullPath,requestId=++serial,m=mode.value
 const current=()=>requestId===serial&&route.fullPath===key
 if(!more){remember(key);readyPath=null}
 const saved=libraryPositions.get(key)
 busy.value=true;err.value=''
 if(m==='album'&&albumHeader.value?.album_id!==route.params.id)albumHeader.value=null
 if(!more){items.value=[];total.value=0;artistName.value=''}
 try{
  let result
  if(m==='album'){
   const header=await api('/tracks?'+query({album:route.params.id,limit:1}));if(!current())return
   albumHeader.value=header.items[0]?{...header.items[0],year:header.year}:null
  }else albumHeader.value=null
  if(m==='artists'||m==='sources'){
   const a=await api(m==='artists'?'/artists?'+query({scope:route.query.scope==='all'?'all':undefined,q:q.value}):'/sources');result={items:a,total:a.length}
  }else{
   const params={q:q.value,favorite:favoriteOnly.value?'1':undefined,sort:sort.value}
   if(m==='album')params.album=route.params.id
   else if(m==='tracks'||m==='favorites'){params.artist_id=route.query.artist_id;params.source=route.query.source}
   result=await fetchLibraryPages(async(offset,limit)=>{const page=await api((m==='albums'?'/albums':'/tracks')+'?'+query({...params,offset,limit}));if(current()&&params.artist_id)artistName.value=page.artist_name;return page},{offset:more?items.value.length:0,count:more?cap:Math.max(cap,saved.count),pageSize:500,isCurrent:current})
  }
  if(!current()||!result)return
  items.value=more?[...items.value,...result.items]:result.items;total.value=result.total
  busy.value=false
  await nextTick()
  if(!current())return
  if(!more){const pane=scrollPane();if(pane)pane.scrollTop=saved.top}
  readyPath=key
 }catch(e){if(current())err.value=e.message}finally{if(current())busy.value=false}
}
watch([()=>route.fullPath,()=>l.revision],()=>{filter.value=q.value;load()},{immediate:true})
watch(()=>l.collectionRevision,()=>{if(favoriteOnly.value)load()});
function search(){router.push({path:route.path,query:{...route.query,q:filter.value||undefined}})}
async function collect(){if(items.value.length===total.value)return items.value;const params={album:mode.value==='album'?route.params.id:undefined,artist_id:route.query.artist_id,source:route.query.source,q:q.value,limit:1000,favorite:favoriteOnly.value?'1':undefined,sort:sort.value};let all=[];for(let i=0;i<total.value;i+=1000){const a=await api('/tracks?'+query({...params,offset:i}));all.push(...a.items);if(!a.items.length)break}return all}

const albumActions=computed(()=>[
 {key:'queue',label:'加入队列',icon:ListPlus},
 {key:'playlist',label:'加入歌单',icon:Plus},
 ...(downloads?[{key:'download',label:'缓存到浏览器',icon:Download,disabled:busy.value||!items.value.length}]:[]),
 {key:'flac',label:'管理 FLAC',icon:FileAudio},
 ...albumExtensionActions.value.map(a=>({key:a.key,label:a.label,icon:Puzzle}))
])
function albumAction(key){const extension=albumExtensionActions.value.find(a=>a.key===key);if(extension){extensions.open(extension,{albumId:route.params.id,name:album.value?.album});return}if(key==='flac')router.push({path:'/flac-manager',query:{scope:'album',album:route.params.id}});else action(key)}
async function action(kind){try{const tracks=await collect();if(kind==='play')p.playList(tracks);else if(kind==='queue'){p.add(tracks);l.notify('已加入队列')}else if(kind==='download')await downloads.request(tracks);else l.choose(tracks)}catch(e){l.fail(e)}}
</script>
<template><section ref="view" class="view runtime-view" :id="mode"><template v-if="mode==='album'"><div class="breadcrumb"><RouterLink to="/albums">专辑</RouterLink><ChevronRight class="ic"/><span>{{album?.album||'专辑详情'}}</span></div><div v-if="album" class="album-hero"><Cover class="hero-art" :cover="album.cover"/><div class="hero-copy"><div class="eyebrow">ALBUM</div><div class="track-heading-line"><h1 :title="album.album">{{album.album}}</h1><span class="track-heading-count">{{total}} 首</span></div><div class="hero-artist">{{album.albumartist}}</div><p class="hero-meta">{{album.source}} · {{album.year||'年份未知'}}</p><div class="quality-line"><span class="pill accent-pill">{{quality(album)}}</span></div><div class="hero-actions"><button class="btn primary" @click="action('play')"><Play class="ic"/>{{favoriteOnly?'播放收藏曲目':'播放专辑'}}</button><UiActionMenu :key="route.params.id" outlined :items="albumActions" label="专辑更多操作" @select="albumAction"/></div></div></div><div class="section-title album-track-toolbar"><h2>曲目</h2><TrackFilterMenu show-favorite :favorite-only="favoriteOnly" :sort="sort" :sort-options="sortOptions" @change="setFilter"/></div><TrackTable :items="items"/></template><template v-else><div class="section-head" :class="{'track-list-heading':trackListing}"><div><div class="eyebrow">{{headingEnglish}}</div><div class="track-heading-line"><h1>{{heading}}</h1><span v-if="!busy||total" class="track-heading-count">{{total}} {{headingUnit}}</span></div><p>{{mode==='favorites'?'聆听你收藏的音乐':mode==='tracks'?(artistName||route.query.source||'浏览音乐库中的全部曲目'):mode==='albums'?'浏览你的专辑收藏':mode==='artists'?'发现音乐库中的艺术家':'按音源浏览你的音乐'}}</p></div><button v-if="mode==='artists'" type="button" class="artist-scope-switch" role="switch" title="包含全部曲目艺术家" :aria-checked="route.query.scope==='all'" @click="setFilter('scope',route.query.scope==='all'?'':'all')"><span class="scope-track"><span/></span>全部艺术家</button></div><!-- <div v-if="mode==='albums'" class="library-stats"><div><span>专辑</span><strong>{{l.stats.albums}}</strong></div><div><span>曲目</span><strong>{{l.stats.tracks}}</strong></div><div><span>艺术家</span><strong>{{l.stats.artists}}</strong></div><div><span>音乐库</span><strong class="stat-status"><i class="live-dot"/>{{l.stats.roots.length}}</strong></div></div> --><div v-if="mode==='albums'||mode==='artists'" class="toolbar live-toolbar discovery-toolbar"><form class="inline-form" @submit.prevent="search"><input v-model="filter" class="field search-field" type="search" :aria-label="mode==='artists'?'搜索艺术家':'搜索曲名 / 专辑 / 艺术家'" :placeholder="mode==='artists'?'搜索艺术家':'搜索曲名 / 专辑 / 艺术家'"><button class="btn"><Search class="ic"/>搜索</button><TrackFilterMenu v-if="mode==='albums'" :sort="sort" :sort-options="albumSortOptions" @change="setFilter"/><button v-if="q" type="button" class="btn" @click="filter='';search()">清除</button></form></div>
<div v-else-if="trackListing" class="track-library-toolbar">
  <form class="track-search-form" @submit.prevent="search">
    <button type="submit" class="track-search-submit" aria-label="搜索" title="搜索"><Search class="ic"/></button>
    <input v-model="filter" type="search" class="track-search-input" aria-label="搜索曲名 / 专辑 / 艺术家" placeholder="搜索曲名 / 专辑 / 艺术家">
    <button v-if="filter||q" type="button" class="track-search-clear" aria-label="清除搜索" title="清除搜索" @click="filter='';search()"><X class="ic"/></button>
  </form>
  <TrackFilterMenu :show-favorite="mode==='tracks'" :favorite-only="favoriteOnly" :sort="sort" :sort-options="sortOptions" :artist="artistName" :source="String(route.query.source||'')" @change="setFilter"/>
  <button type="button" class="btn primary track-play-results" :disabled="busy||!items.length" @click="action('play')"><Play class="ic"/>播放</button>
</div><div v-if="mode==='albums'" class="album-grid"><AlbumCard v-for="a in items" :key="a.id" :album="a"/></div><div v-else-if="mode==='artists'" class="artist-grid"><ArtistCard v-for="a in items" :key="a.id" :artist="a" @changed="load()"/></div><div v-else-if="mode==='sources'" class="source-grid"><RouterLink v-for="a in items" :key="a.name" class="source-card" :to="{path:'/tracks',query:{source:a.name}}"><Database class="ic"/><div><h2>{{a.name}}</h2><p>浏览此音源的曲目</p></div><strong>{{a.count}}<small>首曲目</small></strong><ChevronRight class="ic"/></RouterLink></div><template v-else><TrackTable :items="items"/></template></template><div v-if="l.scan.running" class="notice">正在扫描：{{l.scan.processed||0}} 个文件</div><div v-if="err" class="notice error-text">{{err}} <button class="btn" @click="load()">重试</button></div><div v-else-if="busy" class="empty-state">正在加载…</div><div v-else-if="!items.length&&!['tracks','favorites'].includes(mode)" class="panel empty-state"><Disc3 :size="34"/><h2>暂无音乐</h2><p>添加音乐目录并扫描，或调整搜索条件。</p><RouterLink class="btn primary" to="/settings">音乐库设置</RouterLink></div><button v-if="items.length<total&&!busy" class="btn load-more" @click="load(true)">加载更多 · {{items.length}} / {{total}}</button></section></template>

<style scoped>
.discovery-toolbar .inline-form .field,.discovery-toolbar .inline-form .btn{height:36px}

.artist-scope-switch{display:inline-flex;align-items:center;gap:8px;border:1px solid var(--line);background:var(--surface);color:var(--muted);border-radius:20px;padding:7px 11px;font:inherit;font-size:12px;white-space:nowrap;flex:none;cursor:pointer}
.scope-track{width:29px;height:16px;border-radius:10px;background:var(--line2);padding:2px;display:flex;align-items:center;transition:background .15s}.scope-track span{width:12px;height:12px;border-radius:50%;background:var(--muted);transition:transform .15s}.artist-scope-switch[aria-checked=true]{color:var(--accent)}.artist-scope-switch[aria-checked=true] .scope-track{background:var(--accent)}.artist-scope-switch[aria-checked=true] .scope-track span{transform:translateX(13px);background:var(--surface)}
@media(max-width:740px){.artist-scope-switch{padding:5px 8px;font-size:11px}}
</style>

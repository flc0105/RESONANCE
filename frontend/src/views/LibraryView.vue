<script setup>
import {Mount} from '../extension-contracts.js'
import ArtistCredit from '../components/ArtistCredit.vue'
import {ref,computed,watch,nextTick,onBeforeUnmount} from 'vue';import {useRoute,useRouter,onBeforeRouteLeave,onBeforeRouteUpdate} from 'vue-router';import {Heart,Play,ListStart,ListPlus,Plus,ChevronRight,Disc3,Database,Search,X,FileAudio,Download,Puzzle,FileInput,FileOutput,Pencil} from 'lucide-vue-next';import {api,query,quality,albumDuration} from '../api';import {usePlayer} from '../stores/player';import {useLibrary} from '../stores/library';import Cover from '../components/Cover.vue';import TrackTable from '../components/TrackTable.vue';import UiActionMenu from '../components/ui/UiActionMenu.vue';import TrackFilterMenu from '../components/ui/TrackFilterMenu.vue';import {libraryPositions,fetchLibraryPages} from '../library-position.js'
import {trackSortOptions,favoriteSortOption} from '../track-sort.js'
import {browserStorage,initialListFilters,canSaveListFilters,saveListFilters} from '../session-state.js'
import PlayMenu from '../components/ui/PlayMenu.vue'
import {getWorkspace} from '../workspace'
import ArtistCard from '../components/ArtistCard.vue'
import AlbumCard from '../components/AlbumCard.vue'
import IconButton from '../components/IconButton.vue'
import CollectionExchangeDialog from '../components/CollectionExchangeDialog.vue'
import {useExtensions} from '../extensions/host.js'
import AlbumMetaDialog from '../components/AlbumMetaDialog.vue'
import AlbumMetaSummary from '../components/AlbumMetaSummary.vue'
const extensions=useExtensions()
const albumExtensionActions=computed(()=>extensions?.actions(Mount.ALBUM_ACTIONS)||[])
const route=useRoute(),router=useRouter(),p=usePlayer(),l=useLibrary(),downloads=getWorkspace().downloads?.useActions();const items=ref([]),total=ref(0),busy=ref(false),err=ref(''),filter=ref(''),artistName=ref('');let serial=0,readyPath=null;const view=ref(null)
const mode=computed(()=>route.path.startsWith('/albums/')?'album':route.path.slice(1));const peopleListing=computed(()=>['artists','composers'].includes(mode.value));const trackListing=computed(()=>mode.value==='tracks'||mode.value==='favorites');const albumHeader=ref(null);const album=computed(()=>albumHeader.value||items.value[0]);const heading=computed(()=>({albums:'专辑',artists:'艺术家',composers:'作曲家',sources:'音源分类',tracks:'曲目',album:'专辑',favorites:'我的收藏'})[mode.value]);const headingEnglish=computed(()=>({albums:'ALBUM',artists:'ARTIST',composers:'COMPOSER',sources:'SOURCE',tracks:'TRACK',favorites:'FAVORITES'})[mode.value]);const headingUnit=computed(()=>({albums:'张',artists:'位',composers:'位',sources:'类',tracks:'首',favorites:'首'})[mode.value]);const q=computed(()=>String(route.query.q||''));const cap=100;const storage=browserStorage(),preferences=ref(initialListFilters(storage,route));const favoriteOnly=computed(()=>mode.value==='favorites'||preferences.value.favorite==='1');const sort=computed(()=>preferences.value.sort||'');const sortOptions=[{value:'',label:'默认排序'},{value:'plays',label:'播放次数降序'}];const listingSortOptions=computed(()=>[{value:'',label:'默认排序'},...trackSortOptions,...(mode.value==='favorites'?[favoriteSortOption]:[])]);const artistSortOptions=computed(()=>[{value:'',label:'字母排序'},{value:'plays',label:'总播放次数降序'},{value:'count',label:mode.value==='composers'?'作品数量降序':'专辑数量降序'}]);const artistFilters=computed(()=>[...(mode.value==='artists'?[{key:'scope',label:'艺术家范围',value:preferences.value.scope==='all'?'all':'',options:[{value:'',label:'主创艺术家'},{value:'all',label:'全部艺术家'}]}]:[]),{key:'pinned',label:'收藏',value:preferences.value.pinned==='1'?'1':'',options:[{value:'',label:'全部'},{value:'1',label:'仅收藏（置顶）'}]}]);const albumLiked=computed(()=>l.albumFavorites.includes(route.params.id));const albumFilters=computed(()=>[{key:'favorite',label:'收藏',value:favoriteOnly.value?'1':'',options:[{value:'',label:'全部专辑'},{value:'1',label:'仅收藏'}]}]);const albumSortOptions=[{value:'',label:'艺术家名称'},{value:'album',label:'专辑名称'},{value:'recent',label:'最近添加时间'}];function setFilter(key,value){
 if(key==='artist_id'||key==='composer_id'||key==='source'){router.replace({path:route.path,query:{...route.query,[key]:value||undefined}});return}
 if(!['sort','favorite','scope','pinned'].includes(key)||preferences.value[key]===value)return
 remember(listKey());preferences.value={...preferences.value,[key]:value}
 if(canSaveListFilters(route))saveListFilters(storage,route.path,preferences.value)
 load()
}
const exchange=ref(''),editingAlbum=ref('')
watch(()=>route.params.id,()=>{editingAlbum.value=''})
function associationChanged(identifiers){if(albumHeader.value?.album_id===editingAlbum.value)albumHeader.value={...albumHeader.value,album_identifiers:identifiers}}
function savedAlbumMeta(data,tracksChanged){if(albumHeader.value?.album_id===editingAlbum.value){const {identifiers,...meta}=data;albumHeader.value={...albumHeader.value,album_meta:meta,...(identifiers!==undefined?{album_identifiers:identifiers}:{})}}editingAlbum.value='';l.revision++}
const collectionActions=computed(()=>[{key:'import',label:'导入收藏…',icon:FileInput},{key:'export',label:'导出收藏…',icon:FileOutput}])
watch(mode,()=>{exchange.value=''})
async function imported(result){exchange.value='';try{const state=await api('/collection');l.favorites=state.favorites;l.collectionRevision++;l.notify(`已导入 ${result.added} 首曲目${result.duplicates?`，跳过 ${result.duplicates} 首重复曲目`:''}`)}catch(e){l.fail(e)}}
function listKey(){return route.fullPath+'|'+JSON.stringify(['sort','favorite','scope','pinned'].map(key=>preferences.value[key]||''))}
function scrollPane(){return view.value?.closest('.main')}
function remember(path){const pane=scrollPane();if(pane&&readyPath===path)libraryPositions.remember(path,pane.scrollTop,items.value.length)}
onBeforeRouteLeave((to,from)=>remember(listKey()))
onBeforeRouteUpdate((to,from)=>{if(to.fullPath!==from.fullPath)remember(listKey())})
onBeforeUnmount(()=>{serial++})
async function load(more=false){
 const key=listKey(),requestId=++serial,m=mode.value
 const current=()=>requestId===serial&&listKey()===key
 if(!more){remember(key);readyPath=null}
 const saved=libraryPositions.get(key)
 busy.value=true;err.value=''
 if(m==='album'&&albumHeader.value?.album_id!==route.params.id)albumHeader.value=null
 if(!more){items.value=[];total.value=0;artistName.value=''}
 try{
  let result
  if(m==='album'){
   const header=await api('/tracks?'+query({album:route.params.id,limit:1}));if(!current())return
   albumHeader.value=header.items[0]?{...header.items[0],year:header.year,summary:header.album_summary,album_meta:header.album_meta,album_identifiers:header.album_identifiers,effective_album_meta:header.effective_album_meta}:null
  }else albumHeader.value=null
  if(m==='artists'||m==='composers'||m==='sources'){
   const a=await api(peopleListing.value?'/'+m+'?'+query({scope:m==='artists'&&preferences.value.scope==='all'?'all':undefined,q:q.value,pinned:preferences.value.pinned==='1'?'1':undefined,sort:sort.value}):'/sources');result={items:a,total:a.length}
  }else{
   const params={q:q.value,favorite:favoriteOnly.value?'1':undefined,sort:sort.value}
   if(m==='album')params.album=route.params.id
   else if(m==='tracks'||m==='favorites'){params.artist_id=route.query.artist_id;params.composer_id=route.query.composer_id;params.source=route.query.source}
   result=await fetchLibraryPages(async(offset,limit)=>{const page=await api((m==='albums'?'/albums':'/tracks')+'?'+query({...params,offset,limit}));if(current()&&(params.artist_id||params.composer_id))artistName.value=page.composer_name||page.artist_name;return page},{offset:more?items.value.length:0,count:more?cap:Math.max(cap,saved.count),pageSize:500,isCurrent:current})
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
watch(()=>route.fullPath,()=>{preferences.value=initialListFilters(storage,route);filter.value=q.value;load()},{immediate:true})
watch(()=>l.revision,()=>load())
watch(()=>l.collectionRevision,()=>{if(mode.value!=='albums'&&favoriteOnly.value)load()});
watch(()=>l.albumFavoriteRevision,()=>{if(mode.value==='albums'&&favoriteOnly.value)load()});
function search(){router.push({path:route.path,query:{...route.query,q:filter.value||undefined}})}
async function collect(){
 if(items.value.length===total.value)return items.value
 const key=listKey(),request=serial,params={album:mode.value==='album'?route.params.id:undefined,artist_id:route.query.artist_id,composer_id:route.query.composer_id,source:route.query.source,q:q.value,favorite:favoriteOnly.value?'1':undefined,sort:sort.value}
 const result=await fetchLibraryPages((offset,limit)=>api('/tracks?'+query({...params,offset,limit})),{count:Infinity,pageSize:1000,isCurrent:()=>serial===request&&listKey()===key})
 return result?.items||null
}

const albumActions=computed(()=>[
 {key:'next',label:'添加为下一首',icon:ListStart},
 {key:'queue',label:'添加到队列末尾',icon:ListPlus},
 {key:'playlist',label:'加入歌单',icon:Plus},
 ...(downloads?[{key:'download',label:'缓存到浏览器',icon:Download,disabled:busy.value||!items.value.length}]:[]),
 {key:'edit-meta',label:'编辑专辑元数据',icon:Pencil},
 ...albumExtensionActions.value.map(a=>({key:a.key,label:a.label,icon:a.icon==='file-audio'?FileAudio:Puzzle}))
])
function albumAction(key){if(key==='edit-meta'){editingAlbum.value=route.params.id;return}const extension=albumExtensionActions.value.find(a=>a.key===key);if(extension){extensions.open(extension,{albumId:route.params.id,name:album.value?.album});return}action(key)}
async function action(kind){try{if(kind==='shuffle'){const key=listKey(),request=serial;await p.startRandom({q:q.value,artist_id:String(route.query.artist_id||''),...(route.query.composer_id?{composer_id:String(route.query.composer_id)}:{}),source:String(route.query.source||''),favorite:favoriteOnly.value},()=>serial===request&&listKey()===key,items.value.length===total.value?items.value:null);return}const tracks=await collect();if(!tracks)return;if(kind==='play')trackListing.value?p.playList(tracks,0,false):p.playList(tracks);else if(kind==='next'||kind==='queue'){p.add(tracks,kind==='next');l.notify(kind==='next'?'已添加为下一首':'已添加到队列末尾')}else if(kind==='download')await downloads.request(tracks);else l.choose(tracks)}catch(e){l.fail(e)}}
</script>
<template><section ref="view" class="view runtime-view" :id="mode"><template v-if="mode==='album'"><div class="breadcrumb"><RouterLink to="/albums">专辑</RouterLink><ChevronRight class="ic"/><span>{{album?.album||'专辑详情'}}</span></div><div v-if="album" class="album-hero"><Cover class="hero-art" :cover="album.cover"/><div class="hero-copy"><div class="eyebrow">ALBUM</div><div class="track-heading-line"><h1 :title="album.album">{{album.album}}</h1></div><div class="hero-artist"><ArtistCredit :track="album" primary/></div><p class="hero-meta">{{album.source}}<template v-if="album.effective_album_meta?.meta?.genre?.length"> · {{album.effective_album_meta.meta.genre.join(' · ')}}</template></p><div class="quality-line"><span class="pill accent-pill">{{quality(album)}}</span></div><div class="hero-actions"><button class="btn primary" @click="action('play')"><Play class="ic"/>{{favoriteOnly?'播放收藏曲目':'播放专辑'}}</button><IconButton :icon="Heart" class="album-favorite-button favorite-action" :class="{liked:albumLiked}" :label="albumLiked?'取消收藏专辑':'收藏专辑'" :aria-pressed="albumLiked" :disabled="!!l.albumFavoriteBusy[route.params.id]" @click="l.toggleAlbumFavorite(route.params.id)"/><UiActionMenu :key="route.params.id" outlined :items="albumActions" label="专辑更多操作" @select="albumAction"/></div></div></div><AlbumMetaSummary v-if="album?.album_meta?.meta?.description" :key="route.params.id" :description="album.album_meta.meta.description" :source="album.album_meta.sources?.description" :name="album.album"/><AlbumMetaDialog v-if="album&&editingAlbum===route.params.id" :key="editingAlbum" :album="album" @close="editingAlbum=''" @saved="savedAlbumMeta" @association-changed="associationChanged"/><div class="section-title album-track-toolbar"><h2>曲目</h2><TrackFilterMenu show-favorite :favorite-only="favoriteOnly" :sort="sort" :sort-options="sortOptions" @change="setFilter"/></div><TrackTable :items="items"/></template><template v-else><div class="section-head" :class="{'track-list-heading':trackListing}"><div><div class="eyebrow">{{headingEnglish}}</div><div class="track-heading-line"><h1>{{heading}}</h1><span v-if="!busy||total" class="track-heading-count">{{total}} {{headingUnit}}</span></div><p><ArtistCredit v-if="mode==='tracks'&&artistName&&route.query.artist_id" :track="{artist:artistName,artist_links:[{text:artistName,id:Number(route.query.artist_id)}]}"/><RouterLink v-else-if="mode==='tracks'&&artistName&&route.query.composer_id" class="artist-credit-link" :to="'/composers/'+route.query.composer_id">{{artistName}}</RouterLink><template v-else>{{mode==='favorites'?'聆听你收藏的音乐':mode==='tracks'?(artistName||route.query.source||'浏览音乐库中的全部曲目'):mode==='albums'?'浏览你的专辑收藏':mode==='artists'?'发现音乐库中的艺术家':mode==='composers'?'浏览音乐库中的作曲家':'按音源浏览你的音乐'}}</template></p></div></div><!-- <div v-if="mode==='albums'" class="library-stats"><div><span>专辑</span><strong>{{l.stats.albums}}</strong></div><div><span>曲目</span><strong>{{l.stats.tracks}}</strong></div><div><span>艺术家</span><strong>{{l.stats.artists}}</strong></div><div><span>音乐库</span><strong class="stat-status"><i class="live-dot"/>{{l.stats.roots.length}}</strong></div></div> --><div v-if="mode==='albums'||peopleListing" class="toolbar live-toolbar discovery-toolbar"><form class="inline-form" @submit.prevent="search"><input v-model="filter" class="field search-field" type="search" :aria-label="peopleListing?'搜索'+heading:'搜索曲名 / 专辑 / 艺术家'" :placeholder="peopleListing?'搜索'+heading:'搜索曲名 / 专辑 / 艺术家'"><button class="btn"><Search class="ic"/>搜索</button><TrackFilterMenu v-if="mode==='albums'" :sort="sort" :sort-options="albumSortOptions" :filter-groups="albumFilters" @change="setFilter"/><TrackFilterMenu v-else :sort="sort" :sort-options="artistSortOptions" :filter-groups="artistFilters" @change="setFilter"/><button v-if="q" type="button" class="btn" @click="filter='';search()">清除</button></form></div>
<div v-else-if="trackListing" class="track-library-toolbar">
  <form class="track-search-form" @submit.prevent="search">
    <button type="submit" class="track-search-submit" aria-label="搜索" title="搜索"><Search class="ic"/></button>
    <input v-model="filter" type="search" class="track-search-input" aria-label="搜索曲名 / 专辑 / 艺术家" placeholder="搜索曲名 / 专辑 / 艺术家">
    <button v-if="filter||q" type="button" class="track-search-clear" aria-label="清除搜索" title="清除搜索" @click="filter='';search()"><X class="ic"/></button>
  </form>
  <TrackFilterMenu :show-favorite="mode==='tracks'" :favorite-only="favoriteOnly" :sort="sort" :sort-options="listingSortOptions" :artist="route.query.composer_id?'':artistName" :composer="route.query.composer_id?artistName:''" :source="String(route.query.source||'')" @change="setFilter"/>
  <PlayMenu class="track-play-results" :disabled="busy||!items.length" @play="action('play')" @shuffle="action('shuffle')"/>
  <UiActionMenu v-if="mode==='favorites'" outlined :items="collectionActions" label="收藏更多操作" @select="exchange=$event"/>
</div><div v-if="mode==='albums'" class="album-grid"><AlbumCard v-for="a in items" :key="a.id" :album="a"/></div><div v-else-if="peopleListing" class="artist-grid"><ArtistCard v-for="a in items" :key="a.id" :artist="a" :scope="preferences.scope" :role="mode==='composers'?'composer':'artist'" @changed="l.revision++"/></div><div v-else-if="mode==='sources'" class="source-grid"><RouterLink v-for="a in items" :key="a.name" class="source-card" :to="{path:'/tracks',query:{source:a.name}}"><Database class="ic"/><div><h2>{{a.name}}</h2><p>浏览此音源的曲目</p></div><strong>{{a.count}}<small>首曲目</small></strong><ChevronRight class="ic"/></RouterLink></div><template v-else><TrackTable :items="items"/></template></template><div v-if="l.scan.running" class="notice">正在扫描：{{l.scan.processed||0}} 个文件</div><div v-if="err" class="notice error-text">{{err}} <button class="btn" @click="load()">重试</button></div><div v-else-if="busy" class="empty-state">正在加载…</div><div v-else-if="!items.length&&mode==='albums'&&favoriteOnly" class="panel empty-state"><Heart :size="34"/><h2>暂无收藏专辑</h2></div><div v-else-if="!items.length&&!['tracks','favorites'].includes(mode)" class="panel empty-state"><Disc3 :size="34"/><h2>暂无音乐</h2><p>添加音乐目录并扫描，或调整搜索条件。</p><RouterLink class="btn primary" to="/settings">音乐库设置</RouterLink></div><button v-if="items.length<total&&!busy" class="btn load-more" @click="load(true)">加载更多 · {{items.length}} / {{total}}</button><footer v-if="mode==='album'&&albumHeader&&!busy&&!err" class="album-detail-footer muted"><div>{{albumHeader.album_meta?.meta?.release_date||albumHeader.year||'年份未知'}}</div><div v-if="albumHeader.album_meta?.meta?.release_type">{{albumHeader.album_meta.meta.release_type}}</div><div v-if="albumHeader.summary">{{albumHeader.summary.count}}首 · {{albumDuration(albumHeader.summary.duration)}}</div><div v-if="albumHeader.album_meta?.meta?.copyright" class="album-copyright">{{albumHeader.album_meta.meta.copyright}}</div></footer><CollectionExchangeDialog v-if="mode==='favorites'&&exchange" :action="exchange" target="favorites" name="我的收藏" :count="l.favorites.length" :sort="sort" @close="exchange=''" @done="imported"/></section></template>

<style scoped>
.album-detail-footer{margin-top:24px;font-size:13px;line-height:1.6;overflow-wrap:anywhere}.album-copyright{white-space:pre-wrap}
.discovery-toolbar .inline-form .field,.discovery-toolbar .inline-form .btn{height:36px}
@media(max-width:740px){
 .live-app #album .hero-copy .track-heading-line{flex-wrap:wrap;row-gap:2px}
 .live-app #album .hero-copy .track-heading-line>h1{max-width:100%}
}

.hero-meta{overflow-wrap:anywhere}
.artist-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,max(140px,calc((100% - 140px) / 6))),1fr));gap:38px 28px;align-items:start}
@media(max-width:740px){.artist-grid{grid-template-columns:repeat(auto-fill,minmax(min(100%,115px),1fr));gap:22px 14px}}
</style>

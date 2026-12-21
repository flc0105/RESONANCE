<script setup>
import {settingsLocation} from '../../app/settings-navigation.js'
import UiSearchField from '../../shared/ui/UiSearchField.vue'
import UiPageHeading from '../../shared/ui/UiPageHeading.vue'
import {useRoute,useRouter} from 'vue-router'
import {Heart,Play,ChevronRight,Disc3,Database} from 'lucide-vue-next'
import {quality,albumDuration} from '../../shared/format/media.js'
import {usePlayer} from '../playback/player'
import {useLibrary} from './library'
import {getWorkspace} from '../../app/workspace'
import {useExtensions} from '../../extensions/host.js'
import {useLibraryPage} from './library-page.js'
import ArtistCredit from './components/ArtistCredit.vue'
import Cover from './components/Cover.vue'
import TrackTable from './components/TrackTable.vue'
import UiActionMenu from '../../shared/ui/UiActionMenu.vue'
import TrackFilterMenu from '../../shared/ui/TrackFilterMenu.vue'
import TrackDisplaySettings from './components/TrackDisplaySettings.vue'
import PlayMenu from '../../shared/ui/PlayMenu.vue'
import ArtistCard from './components/ArtistCard.vue'
import AlbumCard from './components/AlbumCard.vue'
import IconButton from '../../shared/ui/IconButton.vue'
import CollectionExchangeDialog from '../collections/components/CollectionExchangeDialog.vue'
import AlbumMetaDialog from '../metadata/components/AlbumMetaDialog.vue'
import AlbumMetaSummary from '../metadata/components/AlbumMetaSummary.vue'
const route=useRoute(),router=useRouter(),p=usePlayer(),l=useLibrary(),downloads=getWorkspace().downloads?.useActions(),extensions=useExtensions()
const {
  items,total,busy,err,filter,artistName,view,mode,
  peopleListing,trackListing,albumHeader,album,heading,headingEnglish,headingUnit,q,
  preferences,favoriteOnly,sort,sortOptions,listingSortOptions,artistSortOptions,artistFilters,albumLiked,
  albumFilters,albumSortOptions,setFilter,exchange,editingAlbum,savedAlbumMeta,collectionActions,imported,
  load,search,albumActions,albumAction,action
}=useLibraryPage({route,router,p,l,downloads,extensions})
</script>
<template><section ref="view" class="view runtime-view" :id="mode"><template v-if="mode==='album'"><div class="breadcrumb"><RouterLink to="/albums">专辑</RouterLink><ChevronRight class="ic"/><span>{{album?.album||'专辑详情'}}</span></div><div v-if="album" class="album-hero"><Cover class="hero-art" :cover="album.cover"/><div class="hero-copy"><div class="eyebrow">ALBUM</div><div class="track-heading-line"><h1 :title="album.album">{{album.album}}</h1></div><div class="hero-artist"><ArtistCredit :track="album" primary/></div><p class="hero-meta">{{album.source}}<template v-if="album.effective_album_meta?.meta?.genre?.length"> · {{album.effective_album_meta.meta.genre.join(' · ')}}</template></p><div class="quality-line"><span class="pill accent-pill">{{quality(album)}}</span></div><div class="hero-actions"><button class="btn primary" @click="action('play')"><Play class="ic"/>{{favoriteOnly?'播放收藏曲目':'播放专辑'}}</button><IconButton :icon="Heart" class="album-favorite-button favorite-action" :class="{liked:albumLiked}" :label="albumLiked?'取消收藏专辑':'收藏专辑'" :aria-pressed="albumLiked" :disabled="!!l.albumFavoriteBusy[route.params.id]" @click="l.toggleAlbumFavorite(route.params.id)"/><UiActionMenu :key="route.params.id" outlined :items="albumActions" label="专辑更多操作" @select="albumAction"/></div></div></div><AlbumMetaSummary v-if="album?.album_meta?.meta?.description" :key="route.params.id" :description="album.album_meta.meta.description" :source="album.album_meta.sources?.description" :name="album.album"/><AlbumMetaDialog v-if="album&&editingAlbum===route.params.id" :key="editingAlbum" :album="album" @close="editingAlbum=''" @saved="savedAlbumMeta"/><div class="section-title album-track-toolbar"><h2>曲目</h2><div class="track-toolbar-actions"><TrackFilterMenu show-favorite :favorite-only="favoriteOnly" :sort="sort" :sort-options="sortOptions" @change="setFilter"/><TrackDisplaySettings scope="album"/></div></div><TrackTable :items="items" column-scope="album"/></template><template v-else><UiPageHeading class="section-head" :class="{'track-list-heading':trackListing||mode==='albums'||peopleListing}" :count="!busy||total?total:null" :count-unit="headingUnit"><template #eyebrow>{{headingEnglish}}</template><template #title>{{heading}}</template><template #subtitle><ArtistCredit v-if="mode==='tracks'&&artistName&&route.query.artist_id" :track="{artist:artistName,artist_links:[{text:artistName,id:Number(route.query.artist_id)}]}"/><RouterLink v-else-if="mode==='tracks'&&artistName&&route.query.composer_id" class="artist-credit-link" :to="'/composers/'+route.query.composer_id">{{artistName}}</RouterLink><template v-else>{{mode==='favorites'?'聆听你收藏的音乐':mode==='tracks'?(artistName||route.query.source||'浏览音乐库中的全部曲目'):mode==='albums'?'浏览你的专辑收藏':mode==='artists'?'发现音乐库中的艺术家':mode==='composers'?'浏览音乐库中的作曲家':'按音源浏览你的音乐'}}</template></template></UiPageHeading><!-- <div v-if="mode==='albums'" class="library-stats"><div><span>专辑</span><strong>{{l.stats.albums}}</strong></div><div><span>曲目</span><strong>{{l.stats.tracks}}</strong></div><div><span>艺术家</span><strong>{{l.stats.artists}}</strong></div><div><span>音乐库</span><strong class="stat-status"><i class="live-dot"/>{{l.stats.libraries.length}}</strong></div></div> --><div v-if="mode==='albums'||peopleListing" class="track-library-toolbar"><UiSearchField v-model="filter" class="track-search-form" layout="leading" :input-attrs="{class:'track-search-input',type:'search','aria-label':peopleListing?'搜索'+heading:'搜索曲名 / 专辑 / 艺术家',placeholder:peopleListing?'搜索'+heading:'搜索曲名 / 专辑 / 艺术家'}" :submit-attrs="{'aria-label':'搜索',title:'搜索'}" :show-clear="!!(filter||q)" :clear-attrs="{class:'track-search-clear','aria-label':'清除搜索',title:'清除搜索'}" @submit="search" @clear="filter='';search()"/><TrackFilterMenu v-if="mode==='albums'" :sort="sort" :sort-options="albumSortOptions" :filter-groups="albumFilters" @change="setFilter"/><TrackFilterMenu v-else :sort="sort" :sort-options="artistSortOptions" :filter-groups="artistFilters" @change="setFilter"/></div>
<div v-else-if="trackListing" class="track-library-toolbar">
  <UiSearchField v-model="filter" class="track-search-form" layout="leading" :input-attrs="{class:'track-search-input',type:'search','aria-label':'搜索曲名 / 专辑 / 艺术家',placeholder:'搜索曲名 / 专辑 / 艺术家'}" :submit-attrs="{class:'track-search-submit','aria-label':'搜索',title:'搜索'}" :show-clear="!!(filter||q)" :clear-attrs="{class:'track-search-clear','aria-label':'清除搜索',title:'清除搜索'}" @submit="search" @clear="filter='';search()"/>
  <TrackFilterMenu :show-favorite="mode==='tracks'" :favorite-only="favoriteOnly" :sort="sort" :sort-options="listingSortOptions" :artist="route.query.composer_id?'':artistName" :composer="route.query.composer_id?artistName:''" :source="String(route.query.source||'')" @change="setFilter"/><TrackDisplaySettings scope="library"/>
  <PlayMenu class="track-play-results" :disabled="busy||!items.length" @play="action('play')" @shuffle="action('shuffle')"/>
  <UiActionMenu v-if="mode==='favorites'" outlined :items="collectionActions" label="收藏更多操作" @select="exchange=$event"/>
</div><div v-if="mode==='albums'" class="album-grid"><AlbumCard v-for="a in items" :key="a.id" :album="a"/></div><div v-else-if="peopleListing" class="artist-grid"><ArtistCard v-for="a in items" :key="a.id" :artist="a" :scope="preferences.scope" :role="mode==='composers'?'composer':'artist'" @changed="l.revision++"/></div><div v-else-if="mode==='sources'" class="source-grid"><RouterLink v-for="a in items" :key="a.name" class="source-card" :to="{path:'/tracks',query:{source:a.name}}"><Database class="ic"/><div><h2>{{a.name}}</h2><p>浏览此音源的曲目</p></div><strong>{{a.count}}<small>首曲目</small></strong><ChevronRight class="ic"/></RouterLink></div><template v-else><TrackTable :items="items"/></template></template><div v-if="l.scan.running" class="notice">正在扫描：{{l.scan.processed||0}} 个文件</div><div v-if="err" class="notice error-text">{{err}} <button class="btn" @click="load()">重试</button></div><div v-else-if="busy" class="empty-state">正在加载…</div><div v-else-if="!items.length&&mode==='albums'&&favoriteOnly" class="panel empty-state"><Heart :size="34"/><h2>暂无收藏专辑</h2></div><div v-else-if="!items.length&&!['tracks','favorites'].includes(mode)" class="panel empty-state"><Disc3 :size="34"/><h2>暂无音乐</h2><p>添加音乐目录并扫描，或调整搜索条件。</p><RouterLink class="btn primary" :to="settingsLocation('library')">音乐库设置</RouterLink></div><button v-if="items.length<total&&!busy" class="btn load-more" @click="load(true)">加载更多 · {{items.length}} / {{total}}</button><footer v-if="mode==='album'&&albumHeader&&!busy&&!err" class="album-detail-footer muted"><div v-if="albumHeader.effective_album_meta?.meta?.release_date">{{albumHeader.effective_album_meta.meta.release_date}}</div><div v-if="albumHeader.album_meta?.meta?.release_type">{{albumHeader.album_meta.meta.release_type}}</div><div v-if="albumHeader.summary">{{albumHeader.summary.count}}首 · {{albumDuration(albumHeader.summary.duration)}}</div><div v-if="albumHeader.effective_album_meta?.meta?.copyright" class="album-copyright">{{albumHeader.effective_album_meta.meta.copyright}}</div></footer><CollectionExchangeDialog v-if="mode==='favorites'&&exchange" :action="exchange" target="favorites" name="我的收藏" :count="l.favorites.length" :sort="sort" @close="exchange=''" @done="imported"/></section></template>

<style scoped>
.album-detail-footer{margin-top:24px;font-size:13px;line-height:1.6;overflow-wrap:anywhere}.album-copyright{white-space:pre-wrap}
@media(max-width:740px){
 .live-app #album .hero-copy .track-heading-line{flex-wrap:wrap;row-gap:2px}
 .live-app #album .hero-copy .track-heading-line>h1{max-width:100%}
}

.hero-meta{overflow-wrap:anywhere}
.artist-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,max(140px,calc((100% - 140px) / 6))),1fr));gap:38px 28px;align-items:start}
@media(max-width:740px){.artist-grid{grid-template-columns:repeat(auto-fill,minmax(min(100%,115px),1fr));gap:22px 14px}}
</style>

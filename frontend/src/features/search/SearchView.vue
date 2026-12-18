<script setup>
import {inject} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {ChevronRight,Play,Search} from 'lucide-vue-next'
import {useLibrary} from '../library/library'
import {usePlayer} from '../playback/player'
import {searchCacheKey} from './global-search.js'
import {useSearchPage} from './search-page.js'
import ArtistCard from '../library/components/ArtistCard.vue'
import AlbumCard from '../library/components/AlbumCard.vue'
import TrackTable from '../library/components/TrackTable.vue'
import TrackDisplaySettings from '../library/components/TrackDisplaySettings.vue'
const route=useRoute(),router=useRouter(),l=useLibrary(),p=usePlayer(),cache=inject(searchCacheKey)
const {
  view,groups,playingAll,keyword,category,labels,units,tabs,
  visibleKinds,visibleGroups,noResults,summary,choose,displayItems,more,retry,
  playAll,remember
}=useSearchPage({route,router,l,p,cache})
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
     <div class="search-group-actions"><TrackDisplaySettings v-if="kind==='tracks'&&groups[kind].total>0" scope="library"/><button v-if="category==='all'&&groups[kind].total>0" class="search-more-link" type="button" @click="choose(kind)">查看全部<ChevronRight class="ic"/></button>
     <button v-else-if="category==='tracks'&&groups[kind].total" type="button" class="btn primary" :disabled="playingAll||groups[kind].busy" @click="playAll"><Play class="ic"/>{{playingAll?'正在准备…':'播放全部'}}</button></div>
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

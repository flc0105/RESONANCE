<script setup>
import UiChoiceGroup from '../../shared/ui/UiChoiceGroup.vue'
import {ref,computed,watch,onMounted,onBeforeUnmount} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {ChevronRight,Play} from 'lucide-vue-next'
import {api,query} from '../../core/http/api'
import {useLibrary} from './library'
import {usePlayer} from '../playback/player'
import {fetchLibraryPages} from './library-position'
import {trackSortOptions} from './track-sort'
import {genreSpans,genreColumns} from './genre-layout'
import AlbumCard from './components/AlbumCard.vue'
import TrackTable from './components/TrackTable.vue'
import TrackFilterMenu from '../../shared/ui/TrackFilterMenu.vue'
import TrackDisplaySettings from './components/TrackDisplaySettings.vue'
import Cover from './components/Cover.vue'
const r=useRoute(),router=useRouter(),l=useLibrary(),p=usePlayer()
const key=computed(()=>typeof r.query.key==='string'?r.query.key:null)
const scope=computed(()=>r.query.scope==='tracks'?'tracks':'albums')
const sort=ref(''),items=ref([]),genre=ref(null),total=ref(0),busy=ref(false),error=ref(''),playing=ref(false),host=ref(null),columns=ref(4)
const spans=computed(()=>genreSpans(items.value.length,columns.value))
const sortOptions=computed(()=>scope.value==='albums'?[{value:'',label:'艺术家名称'},{value:'album',label:'专辑名称'},{value:'recent',label:'最近添加时间'}]:[{value:'',label:'默认排序'},...trackSortOptions])
let serial=0,observer
function path(offset=0,limit=100,kind=scope.value){return '/genres?'+query({key:key.value,scope:kind,sort:kind===scope.value?sort.value:'',offset,limit})}
async function load(more=false){
  const n=++serial;busy.value=true;error.value=''
  if(!more){items.value=[];total.value=0;genre.value=null}
  try{
    const data=await api(path(more?items.value.length:0));if(n!==serial)return
    if(key.value===null){items.value=data;total.value=data.length}
    else{genre.value=data.genre;items.value=more?[...items.value,...data.items]:data.items;total.value=data.total}
  }catch(e){if(n===serial)error.value=e.message}finally{if(n===serial)busy.value=false}
}
function selectScope(value){router.replace({path:'/genres',query:{key:key.value,scope:value==='tracks'?value:undefined}})}
watch([key,scope],()=>{sort.value='';load()},{immediate:true})
watch(()=>l.revision,()=>load())
function changeSort(_,value){if(value!==sort.value){sort.value=value;load()}}
async function play(){
  const n=serial;playing.value=true
  try{const result=await fetchLibraryPages((offset,limit)=>api(path(offset,limit,'tracks')),{count:Infinity,pageSize:500,isCurrent:()=>serial===n});if(result?.items.length&&serial===n)p.playList(result.items,0,false)}catch(e){l.fail(e)}finally{playing.value=false}
}
onMounted(()=>{observer=new ResizeObserver(([entry])=>{columns.value=genreColumns(entry.contentRect.width)});if(host.value)observer.observe(host.value)})
onBeforeUnmount(()=>{serial++;observer?.disconnect()})
</script>
<template>
<section ref="host" class="view runtime-view genre-view" id="genres">
  <div v-if="key!==null" class="breadcrumb"><RouterLink to="/genres">流派</RouterLink><ChevronRight class="ic"/><span>{{genre?.name||key}}</span></div>
  <div class="section-head"><div><div class="eyebrow">GENRE</div><div class="track-heading-line"><h1>{{key===null?'流派':genre?.name||key}}</h1><span v-if="key===null&&!busy" class="track-heading-count">{{total}} 类</span></div></div></div>
  <div v-if="key===null" class="genre-grid" :style="{'--genre-columns':columns}">
    <RouterLink v-for="(item,i) in items" :key="item.id" class="genre-tile" :style="{'--genre-span':spans[i]}" :to="{path:'/genres',query:{key:item.id}}">
      <Cover v-if="item.cover" :cover="item.cover" alt=""/><div class="genre-shade"/>
      <div class="genre-tile-copy"><h2>{{item.name}}</h2><span>{{item.albums}} 张专辑 · {{item.tracks}} 首曲目</span></div>
    </RouterLink>
  </div>
  <template v-else>
    <div class="genre-toolbar"><UiChoiceGroup class="genre-tabs" label="流派范围" variant="primary" :items="[{id:'albums',label:'专辑'+(genre?' · '+genre.albums:'')},{id:'tracks',label:'曲目'+(genre?' · '+genre.tracks:'')}]" :model-value="scope" @update:model-value="selectScope"/><div class="genre-actions"><TrackFilterMenu :sort="sort" :sort-options="sortOptions" @change="changeSort"/><TrackDisplaySettings v-if="scope==='tracks'" scope="library"/><button v-if="scope==='tracks'" class="btn primary" :disabled="busy||playing||!total" @click="play"><Play class="ic"/>播放</button></div></div>
    <div v-if="scope==='albums'" class="album-grid"><AlbumCard v-for="a in items" :key="a.id" :album="a"/></div><TrackTable v-else :items="items"/>
  </template>
  <div v-if="error" class="notice error-text">{{error}} <button class="btn" @click="load()">重试</button></div><div v-else-if="busy" class="empty-state">正在加载…</div><div v-else-if="!items.length" class="empty-state">{{key===null?'暂无流派':scope==='albums'?'暂无专辑':'暂无曲目'}}</div>
  <button v-if="key!==null&&items.length<total&&!busy" class="btn load-more" @click="load(true)">加载更多 · {{items.length}} / {{total}}</button>
</section>
</template>
<style scoped>
.genre-grid{display:grid;grid-template-columns:repeat(var(--genre-columns),minmax(0,1fr));gap:16px;container-type:inline-size}
.genre-tile{grid-column:span var(--genre-span);height:calc((100cqw - (var(--genre-columns) - 1)*16px)/var(--genre-columns));position:relative;isolation:isolate;display:grid;place-items:center;overflow:hidden;background:#4c4b55;color:#fff;text-decoration:none;border-radius:var(--radius,8px);min-width:0}
.genre-tile :deep(.art){position:absolute;inset:0;width:100%;height:100%;max-width:none;object-fit:cover;aspect-ratio:auto;border:0;border-radius:0;filter:saturate(.25);z-index:-2}
.genre-tile :deep(.cover-empty){display:none!important}.genre-shade{position:absolute;inset:0;background:linear-gradient(0deg,rgba(19,18,28,.78),rgba(28,26,43,.35));z-index:-1}
.genre-tile-copy{padding:12px;text-align:center;min-width:0;max-width:100%;overflow-wrap:anywhere}.genre-tile h2{font:600 clamp(16px,2.3cqw,30px)/1.15 Georgia,serif;margin:0;color:inherit}.genre-tile span{display:block;font-size:12px;margin-top:6px;color:rgba(255,255,255,.78)}
.genre-tile:hover .genre-shade{background:rgba(20,20,30,.42)}.genre-tile:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.genre-toolbar,.genre-tabs,.genre-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.genre-toolbar{justify-content:space-between;margin-bottom:20px}
</style>

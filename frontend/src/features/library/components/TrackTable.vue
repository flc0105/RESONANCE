<script setup>
import AlbumCredit from './AlbumCredit.vue'
import {Mount} from '../../../extensions/extension-contracts.js'
import ArtistCredit from './ArtistCredit.vue'
import {trackAlbumTarget,trackArtistTargets} from '../track-navigation.js'
import UiCheckbox from '../../../shared/ui/UiCheckbox.vue'
import {ref,computed,onMounted,onUnmounted,nextTick,watch} from 'vue';import {listenForMenuDismiss} from '../../../shared/ui/dismiss-menu.js'
import {Play,Pause,ListStart,ListPlus,Plus,Info,ChevronUp,ChevronDown,Trash2,Ellipsis,FileAudio,BookOpen,Puzzle,Disc3,Users} from 'lucide-vue-next';import {usePlayer} from '../../playback/player';import {useLibrary} from '../library';import {api} from '../../../core/http/api';import {quality,time} from '../../../shared/format/media.js';import Cover from './Cover.vue';import IconButton from '../../../shared/ui/IconButton.vue';import TrackCollectionActions from '../../collections/components/TrackCollectionActions.vue'
import {getWorkspace} from '../../../app/workspace'
import TrackMergeDialog from './TrackMergeDialog.vue'
import TrackRemoveDialog from './TrackRemoveDialog.vue'
import {GitMerge} from 'lucide-vue-next'
import {useExtensions} from '../../../extensions/host.js'
import {useTrackDisplayPreferences} from '../track-display.js'
const extensions=useExtensions(),extensionActions=computed(()=>extensions.actions(Mount.TRACK_ACTIONS))
const primaryActions=computed(()=>menu.value?extensions.actions(Mount.TRACK_ACTIONS,{trackId:menu.value.t.id,track:menu.value.t}).filter(a=>a.placement==='primary'):[])
const workspace=getWorkspace(),DownloadMenuItem=workspace.downloads?.MenuItem
const albumTarget=track=>trackAlbumTarget(track,workspace.online)
const artistTargets=computed(()=>trackArtistTargets(menu.value?.t,workspace.online))
const props=defineProps({items:{type:Array,default:()=>[]},editable:Boolean,reorderable:{type:Boolean,default:true},selecting:Boolean,selectedItems:{type:Array,default:()=>[]},selectionBusy:Boolean,columnScope:{type:String,default:'library'}});const emit=defineEmits(['remove','move','toggle-selection','toggle-all']);const p=usePlayer(),l=useLibrary()
const display=useTrackDisplayPreferences(props.columnScope),isList=computed(()=>props.columnScope==='album'&&display.view.value==='list')
const showColumn=id=>display.columns.value.includes(id),multiDisc=computed(()=>props.items.some(t=>Number(t.disc)>1))
function trackNumber(t,i){const number=String(t.track??i+1).padStart(2,'0');return multiDisc.value?`${t.disc||1}-${number}`:number}
function trackArtistDiffers(t){const artist=String(t.artist||'').trim(),albumArtist=String(t.albumartist||'').trim();return !!artist&&(!albumArtist||artist.localeCompare(albumArtist,undefined,{sensitivity:'base'})!==0)}
const mergeId=ref(null),removeId=ref(null)
const selectedSet=computed(()=>new Set(props.selectedItems||[]))
const selectedCount=computed(()=>props.items.filter(t=>selectedSet.value.has(t.item_id)).length)
const allSelected=computed(()=>props.items.length>0&&selectedCount.value===props.items.length)
const table=ref(null),menuBox=ref(null),menu=ref(null),menuStyle=ref({});let stopDismiss,trigger=null,menuSerial=0
function closeMenus(){menuSerial++;menu.value=null;trigger=null}
function closeOnScroll(event){if(!(event.target instanceof Node)||!menuBox.value?.contains(event.target))closeMenus()}
function closeOutside(event){if(menu.value&&!menuBox.value?.contains(event.target)&&!trigger?.contains(event.target))closeMenus()}
function closeWithEscape(){if(menu.value){const old=trigger;closeMenus();old?.focus({preventScroll:true})}}
async function placeMenu(button){
  await nextTick();if(trigger!==button||!menuBox.value)return
  const box=menuBox.value,r=button.getBoundingClientRect(),w=box.offsetWidth,h=window.innerHeight
  const contentHeight=box.scrollHeight+box.offsetHeight-box.clientHeight
  const below=Math.max(0,h-r.bottom-11),above=Math.max(0,r.top-11)
  const up=contentHeight>below&&above>below
  const room=up?above:below
  menuStyle.value={left:Math.max(8,Math.min(r.right-w,document.documentElement.clientWidth-w-8))+'px','--track-menu-height':room+'px',...(up?{bottom:h-r.top+3+'px',top:'auto'}:{top:r.bottom+3+'px',bottom:'auto'})}
}
async function openMenu(event,t,i,kind='actions'){
  const button=event.currentTarget;if(trigger===button&&menu.value?.kind===kind){closeMenus();return}
  const serial=++menuSerial;trigger=button;menu.value={t,i,kind,related:[],loading:kind==='related',error:''}
  const r=button.getBoundingClientRect();menuStyle.value={left:Math.max(8,r.right-160)+'px',top:r.bottom+'px',visibility:'hidden'}
  await placeMenu(button)
  if(kind!=='related'||serial!==menuSerial)return
  try{const rows=await api('/tracks/'+encodeURIComponent(t.id)+'/related');if(serial!==menuSerial)return;menu.value.related=rows}
  catch(e){if(serial!==menuSerial)return;menu.value.error=e.message}
  if(serial===menuSerial){menu.value.loading=false;await placeMenu(button)}
}
function openAvailableVersions(){const m=menu.value,button=trigger;if(m&&button)openMenu({currentTarget:button},m.t,m.i,'related')}
function openMerge(){const m=menu.value;if(!getWorkspace().online||m?.t.available!==0)return;mergeId.value=m.t.id;closeMenus()}
function openRemove(){const m=menu.value;if(!getWorkspace().online||m?.t.available!==0)return;removeId.value=m.t.id;closeMenus()}
function extensionAction(action){const m=menu.value,button=trigger;if(!m)return;closeMenus();button?.focus({preventScroll:true});extensions.open(action,{trackId:m.t.id})}
async function menuAction(kind){const m=menu.value;if(!m)return;closeMenus();if(kind==='next'||kind==='queue'){if(m.t.available!==0){if(await p.add([m.t],kind==='next'))l.notify(kind==='next'?'已添加为下一首':'已添加到队列末尾')}}else if(kind==='playlist')l.choose([m.t]);else if(kind==='up')emit('move',m.i,-1);else if(kind==='down')emit('move',m.i,1);else if(kind==='remove')emit('remove',m.t.item_id)}
onMounted(()=>{stopDismiss=listenForMenuDismiss({outside:closeOutside,escape:closeWithEscape});window.addEventListener('scroll',closeOnScroll,true);window.addEventListener('resize',closeMenus)})
onUnmounted(()=>{closeMenus();stopDismiss?.();window.removeEventListener('scroll',closeOnScroll,true);window.removeEventListener('resize',closeMenus)})
watch(()=>props.items,closeMenus)
watch(extensionActions,()=>{if(menu.value?.kind==='actions'&&trigger)placeMenu(trigger)})
function play(i){p.playTrack(props.items,i)}
</script>
<template>
<div class="track-table-root"><div v-if="!isList" ref="table" class="table-wrap track-table-wrap"><table class="tracks"><thead><tr><th v-if="selecting" class="col-select"><UiCheckbox :model-value="allSelected" :indeterminate="selectedCount>0&&!allSelected" :disabled="selectionBusy||!items.length" aria-label="全选当前曲目" @update:model-value="emit('toggle-all',$event)"/></th><th class="col-num">#</th><th class="col-title">曲目</th><th v-if="showColumn('artist')" class="hide-mobile col-artist">艺术家</th><th v-if="showColumn('quality')" class="hide-mobile col-quality">规格</th><th v-if="showColumn('duration')" class="col-time">时长</th><th v-if="showColumn('plays')" class="hide-mobile play-count-col">播放次数</th><th class="col-actions">操作</th></tr></thead><tbody><tr v-for="(t,i) in items" :key="t.item_id||t.id+'-'+i" :class="{'playing-row':p.current?.id===t.id,'offline-row':t.available===0,'batch-selected':selecting&&selectedSet.has(t.item_id)}"><td v-if="selecting" class="col-select"><UiCheckbox :model-value="selectedSet.has(t.item_id)" :disabled="selectionBusy" :aria-label="'选择 '+t.title" @update:model-value="emit('toggle-selection',t.item_id,$event)"/></td><td class="track-num"><IconButton :icon="p.current?.id===t.id&&p.playing?Pause:Play" :label="'播放 '+t.title" :disabled="t.available===0" @click="play(i)"/></td><td><div class="track-title-cell"><div class="track-title plain-button" :class="{'credit-unavailable':t.available===0}" @click="t.available!==0&&play(i)"><Cover class="tiny" :cover="t.cover"/><div><button type="button" class="artist-credit-title" :disabled="t.available===0" @click.stop="play(i)"><strong :title="t.title">{{t.title}}</strong></button><small :title="t.artist+' · '+t.album"><template v-if="showColumn('artist')"><ArtistCredit :track="t"/> · </template><AlbumCredit :name="t.album" :to="albumTarget(t)"/><span v-if="t.available===0"> · 离线</span><span v-if="showColumn('plays')" class="mobile-play-count"> · {{l.counts[t.id]||0}} 次</span></small></div></div><button v-if="t.available!==0&&t.related_count>0" type="button" class="icon-btn track-related" :title="'其他同名曲目 · '+t.related_count" :aria-label="'查看 '+t.title+' 的其他版本（'+t.related_count+'）'" :aria-expanded="menu?.kind==='related'&&menu?.i===i" @click="openMenu($event,t,i,'related')"><BookOpen class="ic"/></button></div></td><td v-if="showColumn('artist')" class="hide-mobile col-artist" :title="t.artist"><ArtistCredit :track="t"/></td><td v-if="showColumn('quality')" class="hide-mobile col-quality"><span class="pill">{{quality(t)}}</span></td><td v-if="showColumn('duration')" class="track-time">{{time(t.duration)}}</td><td v-if="showColumn('plays')" class="hide-mobile play-count-col">{{l.counts[t.id]||0}}</td><td class="row-actions"><div class="track-row-actions"><TrackCollectionActions :track="t" compact only="favorite"/><button type="button" class="icon-btn track-more" aria-label="更多操作" title="更多操作" :aria-expanded="menu?.kind==='actions'&&menu?.i===i" @click="openMenu($event,t,i)"><Ellipsis class="ic"/></button></div></td></tr></tbody></table><p v-if="!items.length" class="empty-state">暂无曲目</p></div>
<div v-else ref="table" class="album-track-list">
 <div v-for="(t,i) in items" :key="t.item_id||t.id+'-'+i" class="album-track-row" :class="{'playing-row':p.current?.id===t.id,'offline-row':t.available===0}">
  <button type="button" class="album-track-play" :disabled="t.available===0" :aria-label="'播放曲目 '+trackNumber(t,i)" @click="play(i)">
   <span class="album-track-number">{{trackNumber(t,i)}}</span>
   <component :is="p.current?.id===t.id&&p.playing?Pause:Play" class="ic album-track-play-icon"/>
  </button>
  <div class="album-track-copy">
   <div class="album-track-title-line">
    <button type="button" class="album-track-title" :disabled="t.available===0" :title="t.title" @click="play(i)">{{t.title}}</button>
   </div>
   <small v-if="trackArtistDiffers(t)||t.available===0" class="album-track-subtitle"><ArtistCredit v-if="trackArtistDiffers(t)" :track="t"/><span v-if="t.available===0">离线</span></small>
  </div>
  <div class="album-track-meta">
   <button v-if="t.available!==0&&t.related_count>0" type="button" class="icon-btn track-related" :title="'其他同名曲目 · '+t.related_count" :aria-label="'查看 '+t.title+' 的其他版本（'+t.related_count+'）'" :aria-expanded="menu?.kind==='related'&&menu?.i===i" @click="openMenu($event,t,i,'related')"><BookOpen class="ic" :stroke-width="1.6"/></button>
   <span class="album-track-duration">{{time(t.duration)}}</span>
  </div>
  <div class="album-track-actions"><TrackCollectionActions :track="t" compact only="favorite"/><button type="button" class="icon-btn track-more" aria-label="更多操作" title="更多操作" :aria-expanded="menu?.kind==='actions'&&menu?.i===i" @click="openMenu($event,t,i)"><Ellipsis class="ic"/></button></div>
 </div>
 <p v-if="!items.length" class="empty-state">暂无曲目</p>
</div>
<Teleport to="body"><div v-if="menu" ref="menuBox" class="menu-pop track-floating-menu track-table-menu" :class="{'track-related-menu':menu.kind==='related'}" :style="menuStyle"><template v-if="menu.kind==='related'"><div class="related-heading"><strong>{{menu.t.title}}</strong><small>{{menu.t.artist}} · {{menu.t.available===0?'可用版本':'其他版本'}}</small></div><div class="related-current"><Cover class="tiny" :cover="menu.t.cover"/><div><strong>{{menu.t.album||'未知专辑'}}</strong><small>{{menu.t.available===0?'离线记录':'当前曲目'}} · {{menu.t.source}} · {{quality(menu.t)}}<template v-if="menu.t.disc||menu.t.track"> · {{menu.t.disc||1}}-{{menu.t.track||0}}</template></small></div></div><p v-if="menu.loading" class="related-message">正在加载…</p><p v-else-if="menu.error" class="related-message error-text">{{menu.error}}</p><p v-else-if="!menu.related.length" class="related-message">没有其他版本</p><RouterLink v-for="other in menu.related" :key="other.id" :to="'/albums/'+encodeURIComponent(other.album_id)" :title="other.rel" @click="closeMenus"><Cover class="tiny" :cover="other.cover"/><div><strong>{{other.album||'未知专辑'}}</strong><small>{{other.source}} · {{quality(other)}}<template v-if="other.disc||other.track"> · {{other.disc||1}}-{{other.track||0}}</template></small></div></RouterLink></template><template v-else><button v-if="menu.t.available===0&&menu.t.related_count>0" @click="openAvailableVersions"><BookOpen class="ic"/>查找可用版本</button><button v-if="getWorkspace().online&&menu.t.available===0" @click="openMerge"><GitMerge class="ic"/>合并记录</button><button v-if="getWorkspace().online&&menu.t.available===0" @click="openRemove"><Trash2 class="ic"/>移除失效</button><button :disabled="menu.t.available===0" @click="menuAction('next')"><ListStart class="ic"/>添加为下一首</button><button :disabled="menu.t.available===0" @click="menuAction('queue')"><ListPlus class="ic"/>添加到队列末尾</button><button @click="menuAction('playlist')"><Plus class="ic"/>加入歌单</button><DownloadMenuItem v-if="DownloadMenuItem" :track="menu.t" @close="closeMenus"/><RouterLink :to="{path:'/info',query:{id:menu.t.id}}" @click="closeMenus"><Info class="ic"/>曲目信息</RouterLink><RouterLink v-if="albumTarget(menu.t)" :to="albumTarget(menu.t)" @click="closeMenus"><Disc3 class="ic"/>转到专辑</RouterLink><RouterLink v-for="target in artistTargets" :key="target.key" :to="target.to" @click="closeMenus"><Users class="ic"/>{{target.label}}</RouterLink><RouterLink v-for="action in primaryActions" :key="action.key" :to="extensions.location(action,{trackId:menu.t.id,track:menu.t})" @click="closeMenus"><component :is="action.icon==='file-audio'?FileAudio:Puzzle" class="ic"/>{{action.label}}</RouterLink><template v-if="editable"><button :disabled="!reorderable" @click="menuAction('up')"><ChevronUp class="ic"/>上移</button><button :disabled="!reorderable" @click="menuAction('down')"><ChevronDown class="ic"/>下移</button><button @click="menuAction('remove')"><Trash2 class="ic"/>移除</button></template><button v-for="action in extensionActions.filter(a=>a.placement!=='primary')" :key="action.key" type="button" @click="extensionAction(action)"><Puzzle class="ic"/>{{action.label}}</button></template></div></Teleport><TrackMergeDialog v-if="mergeId" :source-id="mergeId" @close="mergeId=null"/><TrackRemoveDialog v-if="removeId" :ids="[removeId]" @close="removeId=null"/>
</div>
</template>

<style scoped>
.track-table-wrap .tracks .col-select{width:44px;padding-left:14px;padding-right:6px;text-align:center}
@container (max-width:530px){.track-table-wrap .tracks .col-select{width:36px;padding-left:10px;padding-right:4px}}.col-select :deep(.ui-checkbox){vertical-align:middle}.tracks tr.batch-selected{background:color-mix(in srgb,var(--accent) 8%,transparent)}
</style>

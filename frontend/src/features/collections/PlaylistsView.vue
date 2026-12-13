<script setup>
import {ref,watch,computed} from 'vue';import {useRoute,useRouter} from 'vue-router';import {Plus,ListStart,ListPlus,Trash2,Music,Heart,Pencil,Download,FileInput,FileOutput,ListChecks} from 'lucide-vue-next';import {api} from '../../core/http/api';import {useLibrary} from '../library/library';import {usePlayer} from '../playback/player';import TrackTable from '../library/components/TrackTable.vue';import PlaylistNameDialog from './components/PlaylistNameDialog.vue';import UiDialog from '../../shared/ui/UiDialog.vue'
import {getWorkspace} from '../../app/workspace'
import UiActionMenu from '../../shared/ui/UiActionMenu.vue'
import CollectionExchangeDialog from './components/CollectionExchangeDialog.vue'
import PlayMenu from '../../shared/ui/PlayMenu.vue'
import TrackFilterMenu from '../../shared/ui/TrackFilterMenu.vue'
import {trackSortOptions,favoriteSortOption,playlistTracks} from '../library/track-sort.js'
import {browserStorage,readListFilters,saveListFilters} from '../../app/session/session-state.js'
const r=useRoute(),router=useRouter(),l=useLibrary(),p=usePlayer(),downloads=getWorkspace().downloads?.useActions();const pl=ref(null),err=ref(''),editOpen=ref(false),deleteOpen=ref(false),dialogError=ref(''),busy=ref(false);let serial=0;const id=computed(()=>r.params.id);async function load(){let n=++serial;err.value='';if(!id.value){pl.value=null;return}if(String(pl.value?.id)!==String(id.value))pl.value=null;try{const data=await api('/playlists/'+id.value);if(n===serial)pl.value=data}catch(e){if(n===serial)err.value=e.message}}watch([id,()=>l.revision,()=>l.collectionRevision],load,{immediate:true});watch(id,()=>{editOpen.value=false;deleteOpen.value=false});
const storage=browserStorage(),sort=ref(''),favoriteOnly=ref(false)
const sortOptions=[{value:'',label:'自定义顺序'},...trackSortOptions,favoriteSortOption]
const visible=computed(()=>playlistTracks(pl.value?.items||[],{sort:sort.value,favoriteOnly:favoriteOnly.value,favorites:l.favorites,counts:l.counts}))
const reorderable=computed(()=>!sort.value&&!favoriteOnly.value)
watch(id,value=>{const saved=value?readListFilters(storage,'/playlists/'+value):{};sort.value=saved.sort||'';favoriteOnly.value=saved.favorite==='1'},{immediate:true})
function setFilter(key,value){if(key==='sort')sort.value=value;else if(key==='favorite')favoriteOnly.value=value==='1';else return;if(id.value)saveListFilters(storage,'/playlists/'+id.value,{sort:sort.value,favorite:favoriteOnly.value?'1':''})}
const selecting=ref(false),selectedItems=ref([]),batchRemoveOpen=ref(false)
const selectedTracks=computed(()=>{const ids=new Set(selectedItems.value);return visible.value.filter(t=>ids.has(t.item_id))})
function endSelection(){selecting.value=false;selectedItems.value=[];batchRemoveOpen.value=false}
function toggleSelection(item,checked){if(!selecting.value||busy.value||!visible.value.some(t=>t.item_id===item))return;const ids=new Set(selectedItems.value);if(checked)ids.add(item);else ids.delete(item);selectedItems.value=[...ids]}
function toggleAll(checked){if(!selecting.value||busy.value)return;selectedItems.value=checked?visible.value.map(t=>t.item_id):[]}
watch(id,endSelection)
watch([sort,favoriteOnly],()=>{selectedItems.value=[];batchRemoveOpen.value=false})
watch(visible,rows=>{const ids=new Set(rows.map(t=>t.item_id));selectedItems.value=selectedItems.value.filter(item=>ids.has(item))})
function addSelection(){if(!busy.value&&selectedTracks.value.length)l.choose(selectedTracks.value)}
async function removeSelection(){
 if(busy.value||!selectedTracks.value.length)return
 const pid=id.value,items=selectedTracks.value.map(t=>t.item_id)
 busy.value=true;dialogError.value=''
 try{const result=await api('/playlists/'+pid+'/items','DELETE',{item_ids:items});if(String(id.value)===String(pid)){pl.value=result;selectedItems.value=[];batchRemoveOpen.value=false}await l.refreshPlaylists();l.notify(`已移除 ${items.length} 首曲目`)}catch(e){dialogError.value=e.message||String(e)}finally{busy.value=false}
}
const exchange=ref('')
watch(id,()=>{exchange.value=''})
async function imported(result){exchange.value='';try{await l.refreshPlaylists();l.notify(`已导入 ${result.added} 首曲目${result.duplicates?`，跳过 ${result.duplicates} 首重复曲目`:''}`);if(!id.value)await router.push('/playlists/'+result.playlist_id)}catch(e){l.fail(e)}}
const canPlay=computed(()=>visible.value.some(t=>t.available!==0))
const actions=computed(()=>[
  {key:'next',label:'添加为下一首',icon:ListStart,disabled:!canPlay.value},
  {key:'queue',label:'添加到队列末尾',icon:ListPlus,disabled:!canPlay.value},
  ...(downloads?[{key:'cache',label:'缓存到浏览器',icon:Download,disabled:!canPlay.value}]:[]),
  {key:'batch',label:'批量管理',icon:ListChecks,disabled:busy.value||!visible.value.length},
  {key:'import',label:'导入歌单…',icon:FileInput,disabled:busy.value},
  {key:'export',label:'导出歌单…',icon:FileOutput,disabled:busy.value},
  {key:'edit',label:'编辑歌单',icon:Pencil,disabled:busy.value},
  {key:'delete',label:'删除歌单',icon:Trash2,danger:true,disabled:busy.value}
])
async function shufflePlaylist(){const selected=String(id.value),favorite=favoriteOnly.value;try{await p.startRandom({playlist:selected,favorite},()=>String(id.value)===selected&&favoriteOnly.value===favorite,visible.value)}catch(e){l.fail(e)}}
function chooseAction(key){if(!pl.value)return;if(key==='next'||key==='queue'){p.add(visible.value,key==='next');l.notify(key==='next'?'已添加为下一首':'已添加到队列末尾')}else if(key==='cache')requestDownload();else if(key==='batch'){if(selecting.value)endSelection();else selecting.value=true}else if(key==='import'||key==='export')exchange.value=key;else if(key==='edit')openEdit();else if(key==='delete'){dialogError.value='';deleteOpen.value=true}}
async function requestDownload(){try{await downloads.request(visible.value)}catch(e){l.fail(e)}}
function openEdit(){dialogError.value='';editOpen.value=true}
async function save(name){if(busy.value)return;busy.value=true;dialogError.value='';try{if(id.value){pl.value=await api('/playlists/'+id.value,'PATCH',{name});await l.refreshPlaylists();editOpen.value=false}else{const a=await l.create(name);editOpen.value=false;await router.push('/playlists/'+a.id)}}catch(e){dialogError.value=e.message}finally{busy.value=false}}
async function mutate(method,path,body){if(busy.value)return;busy.value=true;try{const a=await api('/playlists/'+id.value+path,method,body);pl.value=a;await l.refreshPlaylists()}catch(e){l.fail(e)}finally{busy.value=false}}
async function del(){if(busy.value)return;busy.value=true;try{await api('/playlists/'+id.value,'DELETE');deleteOpen.value=false;await l.refreshPlaylists();await router.push('/playlists')}catch(e){dialogError.value=e.message}finally{busy.value=false}}
function move(i,d){if(!reorderable.value)return;let a=pl.value.items.map(x=>x.item_id),j=i+d;if(j<0||j>=a.length)return;[a[i],a[j]]=[a[j],a[i]];mutate('PUT','/order',{item_ids:a})}
</script>
<template><section class="view runtime-view playlist-view" id="playlists"><div class="section-head playlist-heading"><div><div class="eyebrow">PLAYLIST</div><div class="track-heading-line"><h1>{{pl?.name||'我的歌单'}}</h1><span v-if="!id||pl" class="track-heading-count">{{pl?`${pl.items.length} 首`:`${l.playlists.length+1} 个`}}</span></div><p>{{pl?'你收藏在此歌单中的音乐':'创建和整理你的歌单'}}</p></div><div v-if="!id" class="playlist-primary-actions"><button class="btn primary" @click="openEdit"><Plus class="ic"/>创建歌单</button><UiActionMenu outlined :items="[{key:'import',label:'导入歌单…',icon:FileInput}]" label="歌单更多操作" @select="exchange=$event"/></div><div v-else-if="pl" :key="id" class="playlist-primary-actions"><PlayMenu :disabled="!canPlay" @play="p.playList(visible,0,false)" @shuffle="shufflePlaylist"/><TrackFilterMenu show-favorite :favorite-only="favoriteOnly" :sort="sort" :sort-options="sortOptions" @change="setFilter"/><UiActionMenu outlined :items="actions" label="歌单更多操作" @select="chooseAction"/></div></div><p v-if="err" class="notice error-text">{{err}}</p><template v-if="!id"><div class="playlist-grid"><RouterLink class="album-card playlist-card" to="/favorites"><div class="art playlist-art favorite-art"><Heart :size="44" :stroke-width="1.3"/></div><div class="album-line"><strong>我的收藏</strong></div><div class="album-meta">{{l.favorites.length}} 首 · 自动歌单</div></RouterLink><RouterLink v-for="a in l.playlists" :key="a.id" class="album-card playlist-card" :to="'/playlists/'+a.id"><div class="art playlist-art"><Music :size="44" :stroke-width="1.1"/></div><div class="album-line"><strong>{{a.name}}</strong></div><div class="album-meta">{{a.count}} 首</div></RouterLink></div></template><template v-else-if="pl"><div v-if="selecting" class="playlist-batch-toolbar" role="group" aria-label="批量管理"><span class="batch-count">已选 {{selectedTracks.length}} / {{visible.length}} 首</span><div class="batch-actions"><button class="btn" :disabled="busy||!selectedTracks.length" @click="addSelection"><Plus class="ic"/>加入歌单</button><button class="btn" :disabled="busy||!selectedTracks.length" @click="dialogError='';batchRemoveOpen=true"><Trash2 class="ic"/>移除</button><button class="btn" :disabled="busy" @click="endSelection">完成</button></div></div><TrackTable :items="visible" editable :reorderable="reorderable" :selecting="selecting" :selected-items="selectedItems" :selection-busy="busy" @toggle-selection="toggleSelection" @toggle-all="toggleAll" @remove="i=>mutate('DELETE','/items/'+i)" @move="move"/></template><UiDialog v-model="batchRemoveOpen" title="移除曲目" :description="`从此歌单移除 ${selectedTracks.length} 首曲目？`" :busy="busy"><p v-if="dialogError" class="error-text" role="alert">{{dialogError}}</p><template #footer><button class="btn" :disabled="busy" @click="batchRemoveOpen=false">取消</button><button class="btn primary" :disabled="busy||!selectedTracks.length" @click="removeSelection">移除</button></template></UiDialog><PlaylistNameDialog v-model="editOpen" :editing="!!id" :initial="pl?.name||''" :busy="busy" :error="dialogError" @save="save"/><UiDialog v-model="deleteOpen" title="删除歌单" :description="`删除 ${pl?.name||''}？`" :busy="busy"><p v-if="dialogError" class="error-text" role="alert">{{dialogError}}</p><template #footer><button class="btn" :disabled="busy" @click="deleteOpen=false">取消</button><button class="btn primary" :disabled="busy" @click="del">删除歌单</button></template></UiDialog><CollectionExchangeDialog v-if="exchange" :action="exchange" :target="id?'playlist':'new'" :playlist-id="id?Number(id):undefined" :name="pl?.name" :count="pl?.items.length" @close="exchange=''" @done="imported"/></section></template>

<style scoped>
.playlist-primary-actions{display:flex;align-items:center;gap:10px;flex:none}.playlist-primary-actions .btn{white-space:nowrap;height:36px}.playlist-batch-toolbar{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;padding:8px 0;margin-bottom:4px}.batch-count{font-size:13px;color:var(--muted);white-space:nowrap}.batch-actions{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.batch-actions .btn{height:32px;white-space:nowrap;padding:0 9px;font-size:12px}
</style>

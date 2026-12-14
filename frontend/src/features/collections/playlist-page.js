import {ref,watch,computed} from 'vue'
import {ListStart,ListPlus,Trash2,Pencil,Download,FileInput,FileOutput,ListChecks} from 'lucide-vue-next'
import {api} from '../../core/http/api'
import {trackSortOptions,favoriteSortOption,playlistTracks} from '../library/track-sort.js'
import {browserStorage,readListFilters,saveListFilters} from '../../app/session/session-state.js'

// One routed playlist instance owns its filters, selection, dialogs and requests.
export function usePlaylistPage({r,router,l,p,downloads}){
const pl=ref(null),err=ref(''),loading=ref(false),editOpen=ref(false),deleteOpen=ref(false),dialogError=ref(''),busy=ref(false);let serial=0;const id=computed(()=>r.params.id);async function load(){const n=++serial,pid=id.value;err.value='';if(!pid){pl.value=null;loading.value=false;return}if(String(pl.value?.id)!==String(pid))pl.value=null;loading.value=true;try{const data=await api('/playlists/'+pid);if(n===serial&&id.value===pid)pl.value=data}catch(e){if(n===serial&&id.value===pid)err.value=e.message}finally{if(n===serial&&id.value===pid)loading.value=false}}watch([id,()=>l.revision,()=>l.collectionRevision],load,{immediate:true});watch(id,()=>{editOpen.value=false;deleteOpen.value=false});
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
async function chooseAction(key){if(!pl.value)return;if(key==='next'||key==='queue'){if(await p.add(visible.value,key==='next'))l.notify(key==='next'?'已添加为下一首':'已添加到队列末尾')}else if(key==='cache')requestDownload();else if(key==='batch'){if(selecting.value)endSelection();else selecting.value=true}else if(key==='import'||key==='export')exchange.value=key;else if(key==='edit')openEdit();else if(key==='delete'){dialogError.value='';deleteOpen.value=true}}
async function requestDownload(){try{await downloads.request(visible.value)}catch(e){l.fail(e)}}
function openEdit(){dialogError.value='';editOpen.value=true}
async function save(name){if(busy.value)return;busy.value=true;dialogError.value='';try{if(id.value){pl.value=await api('/playlists/'+id.value,'PATCH',{name});await l.refreshPlaylists();editOpen.value=false}else{const a=await l.create(name);editOpen.value=false;await router.push('/playlists/'+a.id)}}catch(e){dialogError.value=e.message}finally{busy.value=false}}
async function mutate(method,path,body){if(busy.value)return;busy.value=true;try{const a=await api('/playlists/'+id.value+path,method,body);pl.value=a;await l.refreshPlaylists()}catch(e){l.fail(e)}finally{busy.value=false}}
async function del(){if(busy.value)return;busy.value=true;try{await api('/playlists/'+id.value,'DELETE');deleteOpen.value=false;await l.refreshPlaylists();await router.push('/playlists')}catch(e){dialogError.value=e.message}finally{busy.value=false}}
function move(i,d){if(!reorderable.value)return;let a=pl.value.items.map(x=>x.item_id),j=i+d;if(j<0||j>=a.length)return;[a[i],a[j]]=[a[j],a[i]];mutate('PUT','/order',{item_ids:a})}

return {pl,err,loading,editOpen,deleteOpen,dialogError,busy,id,load,sort,favoriteOnly,sortOptions,visible,reorderable,setFilter,selecting,selectedItems,batchRemoveOpen,selectedTracks,endSelection,toggleSelection,toggleAll,addSelection,removeSelection,exchange,imported,canPlay,actions,shufflePlaylist,chooseAction,openEdit,save,mutate,del,move}
}

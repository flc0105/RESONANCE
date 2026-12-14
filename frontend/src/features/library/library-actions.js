import {ref,computed,watch} from 'vue'
import {ListStart,ListPlus,Plus,FileAudio,Download,Puzzle,FileInput,FileOutput,Pencil} from 'lucide-vue-next'
import {api} from '../../core/http/api.js'
import {Mount} from '../../extensions/extension-contracts.js'

// Selection actions consume the current listing; only the listing owns its request generation.
export function useLibraryActions({route,p,l,downloads,extensions},{mode,albumHeader,album,busy,items,total,trackListing,q,favoriteOnly,collect,captureSelection}){
const albumExtensionActions=computed(()=>extensions?.actions(Mount.ALBUM_ACTIONS)||[])
const exchange=ref(''),editingAlbum=ref('')
watch(()=>route.params.id,()=>{editingAlbum.value=''})
function savedAlbumMeta(data){if(albumHeader.value?.album_id===editingAlbum.value)albumHeader.value={...albumHeader.value,album_meta:data};editingAlbum.value='';l.revision++}
const collectionActions=computed(()=>[{key:'import',label:'导入收藏…',icon:FileInput},{key:'export',label:'导出收藏…',icon:FileOutput}])
watch(mode,()=>{exchange.value=''})
async function imported(result){exchange.value='';try{const state=await api('/collection');l.favorites=state.favorites;l.collectionRevision++;l.notify(`已导入 ${result.added} 首曲目${result.duplicates?`，跳过 ${result.duplicates} 首重复曲目`:''}`)}catch(e){l.fail(e)}}
const albumActions=computed(()=>[
 {key:'next',label:'添加为下一首',icon:ListStart},
 {key:'queue',label:'添加到队列末尾',icon:ListPlus},
 {key:'playlist',label:'加入歌单',icon:Plus},
 ...(downloads?[{key:'download',label:'缓存到浏览器',icon:Download,disabled:busy.value||!items.value.length}]:[]),
 {key:'edit-meta',label:'编辑专辑元数据',icon:Pencil},
 ...albumExtensionActions.value.map(a=>({key:a.key,label:a.label,icon:a.icon==='file-audio'?FileAudio:Puzzle}))
])
function albumAction(key){if(key==='edit-meta'){editingAlbum.value=route.params.id;return}const extension=albumExtensionActions.value.find(a=>a.key===key);if(extension){extensions.open(extension,{albumId:route.params.id,name:album.value?.album});return}action(key)}
async function action(kind){try{if(kind==='shuffle'){const current=captureSelection();await p.startRandom({q:q.value,artist_id:String(route.query.artist_id||''),...(route.query.composer_id?{composer_id:String(route.query.composer_id)}:{}),source:String(route.query.source||''),favorite:favoriteOnly.value},current,items.value.length===total.value?items.value:null);return}const tracks=await collect();if(!tracks)return;if(kind==='play')trackListing.value?p.playList(tracks,0,false):p.playList(tracks);else if(kind==='next'||kind==='queue'){if(await p.add(tracks,kind==='next'))l.notify(kind==='next'?'已添加为下一首':'已添加到队列末尾')}else if(kind==='download')await downloads.request(tracks);else l.choose(tracks)}catch(e){l.fail(e)}}

return {exchange,editingAlbum,savedAlbumMeta,collectionActions,imported,albumActions,albumAction,action}
}

import {ref,computed,nextTick,onMounted} from 'vue'
import {api,query} from '../../core/http/api.js'
import {Mount} from '../../extensions/extension-contracts.js'
import {listenForMenuDismiss} from '../../shared/ui/dismiss-menu.js'

// Folder / track selection and actions use the generic extension host only.
export function useFolderMenu({l,p,downloads,extensions}){
const folderExtensionActions=computed(()=>extensions?.actions(Mount.FOLDER_ACTIONS)||[])
const primaryContext=computed(()=>menu.value?.track?{trackId:menu.value.track.id,track:menu.value.track}:{library_id:menu.value?.library_id,path:menu.value?.path,name:menu.value?.name})
const fileExtensionActions=computed(()=>menu.value?.track?(extensions?.actions(Mount.FILE_ACTIONS,primaryContext.value)||[]):[])
const primaryActions=computed(()=>menu.value?(extensions?.actions(menu.value.track?Mount.TRACK_ACTIONS:Mount.FOLDER_ACTIONS,primaryContext.value)||[]).filter(a=>a.placement==='primary'):[])
const menu=ref(null),menuBox=ref(null)
const menuWritable=computed(()=>!!l.stats.libraries.find(x=>x.id===menu.value?.library_id)?.online&&!l.scan?.running)
async function action(kind){const selection=menu.value;closeMenu();if(!selection)return;try{let a=[];if(selection.track){a=[selection.track]}else{let offset=0;while(true){const result=await api('/tracks?'+query({library_id:selection.library_id,folder:selection.path,limit:1000,offset}));a.push(...result.items);offset+=result.items.length;if(offset>=result.total||!result.items.length)break}}if(!a.length){l.notify('目录下暂无已索引音乐');return}if(kind==='play')selection.track?p.playTrack(a):p.playList(a);else if(kind==='next'||kind==='queue'){if(await p.add(a,kind==='next'))l.notify(kind==='next'?'已添加为下一首':'已添加到队列末尾')}else if(kind==='download')await downloads.request(a);else l.choose(a)}catch(e){l.fail(e)}}
async function scanFolder(){const selection=menu.value;closeMenu();if(!selection||selection.track||l.scan.running)return;try{await l.start(false,{library_id:selection.library_id,...(selection.path?{folder:selection.path}:{})})}catch(e){l.fail(e)}}
function closeMenu(){menu.value=null}
function extensionAction(action){const selection=menu.value;closeMenu();if(selection&&!selection.track)extensions.open(action,{library_id:selection.library_id,path:selection.path,name:selection.name})}
function fileExtensionAction(action){const selection=menu.value;const context=primaryContext.value;closeMenu();if(selection?.track)extensions.open(action,context)}
async function openMenu(event,selection){const box=event.currentTarget.getBoundingClientRect();const pointer=event.type==='contextmenu';menu.value={...selection,x:pointer?event.clientX:box.right,y:pointer?event.clientY:box.bottom};await nextTick();if(!menu.value||!menuBox.value)return;const rect=menuBox.value.getBoundingClientRect();menu.value={...menu.value,x:Math.max(8,Math.min(menu.value.x,window.innerWidth-rect.width-8)),y:Math.max(8,Math.min(menu.value.y,window.innerHeight-rect.height-8))};menuBox.value.querySelector('button')?.focus({preventScroll:true})}
function folderMenu(e,id,rel,name){openMenu(e,{library_id:id,path:rel,name,directory:true,origin:e.currentTarget.classList.contains('node-line')?'tree':'path'})}
function rowMenu(e,f,id){openMenu(e,{library_id:id,path:f.rel,name:f.name,directory:!!f.directory,track:f.track,origin:'row'})}
function outside(e){if(menu.value&&!menuBox.value?.contains(e.target))closeMenu()}
function key(e){if(e.key==='Escape')closeMenu()}
function dismissOnScroll(e){if(!(e.target instanceof Node)||!menuBox.value?.contains(e.target))closeMenu()}
let stopDismiss
onMounted(()=>{stopDismiss=listenForMenuDismiss({outside,escape:key});window.addEventListener('resize',closeMenu);window.addEventListener('scroll',dismissOnScroll,true)})
function disposeMenu(){stopDismiss?.();window.removeEventListener('resize',closeMenu);window.removeEventListener('scroll',dismissOnScroll,true)}
return {disposeMenu,menu,menuBox,closeMenu,action,scanFolder,extensionAction,openMenu,folderMenu,rowMenu,folderExtensionActions,fileExtensionActions,fileExtensionAction,primaryContext,primaryActions,menuWritable}
}

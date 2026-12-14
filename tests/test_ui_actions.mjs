import {readFeatureSource,featureScript} from './feature-page-fixture.mjs'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {trackAlbumTarget,trackArtistTargets} from '../frontend/src/features/library/track-navigation.js'
import {artistCreditLookupKey} from '../frontend/src/features/library/artist-credit.js'
import {albumFields,trackFields} from '../frontend/src/features/metadata/metadata-fields.js'
import {Mount} from '../frontend/src/extensions/extension-contracts.js'
import {loadExtensions,registeredActions,registeredPages} from '../frontend/src/extensions/registry.js'
import {extensionEntries} from './extension-fixture.mjs'
await loadExtensions(await extensionEntries())

const src=readFeatureSource
const script=featureScript
const instantiate=(text,args,result)=>{if(text.includes('const associationActions=')&&!args.useExtensions)args={useExtensions:()=>null,...args};return new Function('albumFields','trackFields','trackAlbumTarget','trackArtistTargets',...Object.keys(args),script(text)+'\nreturn '+result)(albumFields,trackFields,trackAlbumTarget,trackArtistTargets,...Object.values(args))}
const ref=value=>({value}),computed=fn=>({get value(){return fn()}})

test('action menu anchors in viewport, ignores disabled items, dismisses and restores focus',async()=>{
  const calls=[],listeners=new Map();let dismiss,unmount,focused=0,cleanup=0
  const button={getBoundingClientRect:()=>({right:310,top:580,bottom:614}),focus:()=>focused++}
  const first={focus:()=>calls.push('focus item')}
  const win={innerHeight:640,addEventListener:(n,f)=>listeners.set(n,f),removeEventListener:n=>listeners.delete(n)}
  const menu=instantiate(await src('shared/ui/UiActionMenu.vue'),{ref,nextTick:async()=>{},onBeforeUnmount:f=>unmount=f,useId:()=>1,watch:()=>{},defineProps:()=>({items:[]}),defineEmits:()=> (...a)=>calls.push(a),listenForMenuDismiss:x=>{dismiss=x;return ()=>cleanup++},window:win,document:{documentElement:{clientWidth:320},activeElement:first}},'{anchor,popup,opened,position,open,select,key,scroll}')
  menu.anchor.value={querySelector:()=>button,contains:x=>x===button};menu.popup.value={scrollHeight:180,querySelectorAll:()=>[first],contains:()=>false}
  await menu.open();assert.equal(menu.opened.value,true);assert.equal(menu.position.value.bottom,'65px');assert.equal(menu.position.value.left,'126px');assert.equal(listeners.size,2)
  menu.select({disabled:true,key:'delete'});assert.ok(menu.opened.value);menu.select({key:'edit'});assert.equal(menu.opened.value,false);assert.deepEqual(calls.at(-1),['select','edit']);assert.equal(focused,1);assert.equal(listeners.size,0)
  await menu.open();menu.scroll({target:{contains:()=>false}});assert.equal(menu.opened.value,true);dismiss.escape({preventDefault(){}});assert.equal(menu.opened.value,false);assert.equal(focused,2)
  await menu.open();dismiss.outside({target:button});assert.equal(menu.opened.value,true);dismiss.outside({target:{}});assert.equal(menu.opened.value,false);await menu.open();unmount();assert.equal(listeners.size,0);assert.equal(cleanup,4)
})

test('download actions preserve offline-only playback, confirmation, selection and local deletion',async()=>{
  const text=await src('features/offline/DownloadsView.vue')
  const listRows=[{id:'a',track:{title:'One',artist:'Artist',album_id:'album/a',artist_links:[{text:'Artist',id:7}]},bytes:20},{id:'b',track:{title:'Two'},bytes:30}]
  for(const offline of [false,true]){
    let busy=false,rows=listRows.slice(),updateCredits,identityChanged=false;const calls=[]
    const p={queue:[{id:'a'},{id:'b'}],remove:i=>{calls.push(['queue remove',i]);p.queue.splice(i,1)},playList:(...a)=>calls.push(['play',...a]),add:(items,next)=>calls.push(['add',items,next])}
    const state=instantiate(text,{ref,shallowRef:ref,computed,artistCreditLookupKey,inject:()=>({read:async id=>{const track=listRows.find(r=>r.id===id)?.track;return track?{id,album_id:identityChanged?'new-album':track.album_id,artist_links:identityChanged?[{text:'Artist',id:8}]:track.artist_links}:null}}),watch:(sources,fn)=>{if(Array.isArray(sources))updateCredits=()=>fn([sources[0].value,0],null,()=>{})},onMounted:()=>{},useRouter:()=>({push:v=>calls.push(['route',v])}),usePlayer:()=>p,useLibrary:()=>({notify(){}}),useDownloads:()=>({busy:()=>busy,state:{jobs:[]},removed:ids=>calls.push(['removed',ids])}),isOffline:()=>offline,list:async()=>rows,remove:async ids=>{calls.push(['delete',ids]);rows=rows.filter(r=>!ids.includes(r.id))},localTrack:r=>({id:r.id}),Info:'Info',Trash2:'Trash2',ListStart:'ListStart',ListPlus:'ListPlus',Disc3:'Disc3',Users:'Users'},'{bulkActions,bulkAction,refresh,visible,localSelected,selectLocal,play,enqueue,rowActions,rowAction,deleteIds,confirmDelete,requestDelete,filter,filteredBytes}')
    await state.refresh();await updateCredits();assert.equal(state.filteredBytes.value,50);state.filter.value='one';assert.equal(state.filteredBytes.value,20);state.filter.value='';state.visible.value.forEach(r=>state.selectLocal(r.id,true));assert.deepEqual(state.localSelected.value,['a','b'])
    assert.deepEqual(state.bulkActions.value.map(x=>x.key),offline?['next','queue','delete']:['delete']);state.play('a');state.bulkAction('queue');assert.equal(calls.some(c=>c[0]==='play'),offline);assert.equal(calls.some(c=>c[0]==='add'),offline);state.bulkAction('next');if(offline)assert.deepEqual(calls.filter(c=>c[0]==='add').map(c=>c[2]),[false,true])
    assert.deepEqual(state.rowActions(listRows[0]).map(r=>r.key),offline?['info','delete']:['album','artist:7','delete']);state.rowAction('album',listRows[0]);state.rowAction('artist:7',listRows[0]);assert.deepEqual(calls.filter(c=>c[0]==='route'),offline?[]:[['route','/albums/album%2Fa'],['route','/artists/7']])
    identityChanged=true;await updateCredits();assert.deepEqual(state.rowActions(listRows[0]).map(r=>r.key),offline?['info','delete']:['artist:8','delete']);identityChanged=false;await updateCredits()
    busy=true;state.bulkAction('delete');assert.deepEqual(state.deleteIds.value,[]);state.rowAction('delete',listRows[0]);assert.deepEqual(state.deleteIds.value,[]);busy=false
    state.rowAction('delete',listRows[0]);assert.deepEqual(state.deleteIds.value,['a']);assert.ok(!calls.some(c=>c[0]==='delete'));await state.confirmDelete();assert.deepEqual(state.localSelected.value,['b']);assert.equal(p.queue.some(x=>x.id==='a'),!offline)
    state.bulkAction('delete');await state.confirmDelete();assert.equal(state.visible.value.length,0)
  }
})

test('UI entry points retain playlist operations and distinguish stale references',async()=>{
  const playlist=await src('features/collections/PlaylistsView.vue'),track=await src('features/library/components/TrackTable.vue'),favorites=await src('features/library/LibraryView.vue'),signal=await src('features/playback/components/SignalPathPanel.vue'),downloads=await src('features/offline/DownloadsView.vue')
  assert.match(playlist,/<UiActionMenu outlined :items="actions"/);for(const key of ['queue','cache','edit','delete'])assert.match(playlist,new RegExp("key:'"+key+"'"));assert.doesNotMatch(playlist,/class="hero-actions playlist-actions"/)
  assert.match(track,/v-if="t.available!==0&&t.related_count>0"/);assert.match(track,/v-if="menu.t.available===0&&menu.t.related_count>0"/);assert.match(track,/openAvailableVersions/);assert.match(track,/<TrackCollectionActions :track="t" compact only="favorite"\/>/);assert.match(track,/menuAction\('playlist'\)/)
  assert.doesNotMatch(favorites,/自动汇总已收藏曲目/);assert.match(signal,/step\[1\]==='OUTPUT'&&isCurrent/);assert.equal((signal.match(/刷新输出设备/g)||[]).length,1)
  assert.match(downloads,/<table class="tracks">/);assert.match(downloads,/<UiActionMenu :items="rowActions\(record\)"/);assert.match(downloads,/<DownloadTasks :jobs="tasks"/)
})


test('cover uses separate shuffle and repeat controls, sharing the same Store as the bottom player',async()=>{
 const text=await src('features/playback/components/PlayerControls.vue')
 assert.equal((text.match(/@click="p.toggleShuffle\(\)"/g)||[]).length,1)
 assert.equal((text.match(/@click="p.cycleRepeat\(\)"/g)||[]).length,1)
 assert.match(text,/:active="p.shuffle"/);assert.match(text,/:active="p.repeat!=='off'"/);assert.match(text,/p.repeat==='one'\?Repeat1:Repeat/)
 assert.doesNotMatch(text,/UiActionMenu|modeIcon|slot name="leading"/)
})

test('download and cover retain compact actions, both lyric layouts use shared tools',async()=>{
 const downloads=await src('features/offline/DownloadsView.vue'),view=await src('features/playback/PlaybackView.vue'),menu=await src('shared/ui/UiActionMenu.vue'),tools=await src('features/playback/components/LyricTools.vue')
 assert.doesNotMatch(downloads,/switchMode|进入 Offline|返回 Online/);assert.match(downloads,/<UiActionMenu :items="bulkActions"/);assert.match(downloads,/播放全部/)
 const cover=await src('features/playback/components/NowPlayingPanel.vue');assert.match(view,/<NowPlayingPanel[^>]*@playlist="l.choose\(\[t\]\)"/);assert.match(cover,/<PlayerControls large\/>/);assert.match(cover,/<div class="now-actions">[\s\S]*<TrackCollectionActions :track="t" link only="favorite"/);assert.match(cover,/添加到歌单/);assert.doesNotMatch(cover,/播放队列|音频链路/)
 assert.match(menu,/<slot name="footer"/);assert.match(menu,/menuitemcheckbox/);assert.match(view,/key:'translation'/);assert.doesNotMatch(view,/key:'follow'/);assert.match(view,/key:'favorite'/);assert.match(view,/key:'playlist'/)
 assert.equal((view.match(/<LyricTools /g)||[]).length,2);assert.match(tools,/class="btn lyric-extension-trigger"[\s\S]*<IconButton class="lyric-follow" :icon="LocateFixed"[\s\S]*<UiActionMenu/);assert.match(tools,/emit\('adjust-offset',-.25\)/);assert.match(tools,/emit\('adjust-offset',.25\)/)
})

test('track info and lyric menus use current track and respect offline and availability guards',async()=>{
 const text=await src('features/playback/PlaybackView.vue'),handlers=text.slice(text.indexOf('const collectionActions='),text.indexOf('watch([target,mode,explicit]'))
 for(const offline of [true,false]){
  const t=ref({id:'a',codec:'FLAC',available:1,album_id:'album/a',artist:'A & B',artist_links:[{text:'A',id:11},{text:' & '},{text:'B',id:12}]}),translation=ref(true),calls=[],l={favorites:['a'],favoriteBusy:{},toggleFavorite:id=>calls.push(['favorite',id]),choose:items=>calls.push(['choose',items])},router={push:v=>calls.push(['route',v])}
  const args={Mount,trackAlbumTarget,trackArtistTargets,Disc3:'Disc3',Users:'Users',useExtensions:()=>({actions:(mount,context)=>registeredActions(['flac_manager'],mount,context),open:(a,c)=>calls.push(['extension',a.key,a.pageContext(c)])}),Puzzle:'Puzzle',computed,t,translation,offline,l,router,Languages:'Languages',Heart:'Heart',ListStart:'ListStart',ListPlus:'ListPlus',FileAudio:'FileAudio'}
  const state=new Function(...Object.keys(args),handlers+'\nreturn {lyricActions,lyricAction,infoActions,infoAction}')(...Object.values(args))
  assert.deepEqual(state.lyricActions.value.map(x=>x.key),offline?['translation']:['translation','favorite','playlist']);state.lyricAction('translation');assert.equal(translation.value,false)
  assert.deepEqual(state.infoActions.value.map(x=>x.key),offline?[]:['favorite','playlist','album','artist:11','artist:12','flac_manager:track']);state.lyricAction('favorite');state.infoAction('playlist');state.infoAction('flac_manager:track');assert.equal(calls.length,offline?0:3)
  if(!offline)assert.deepEqual(calls[2],['extension','flac_manager:track',{scope:'track',id:'a'}])
  l.favoriteBusy.a=true;state.lyricAction('favorite');assert.equal(calls.length,offline?0:3)
  t.value={id:'b',codec:'FLAC',available:0};assert.ok(!state.infoActions.value.some(x=>x.key==='flac_manager:track'));state.infoAction('flac_manager:track');assert.equal(calls.length,offline?0:3)
  t.value={id:'c',codec:'AAC',available:1};assert.ok(!state.infoActions.value.some(x=>x.key==='flac_manager:track'));assert.ok(!state.infoActions.value.some(x=>x.to))
  t.value={id:'d',codec:'FLAC',available:1,album_id:'album/a',artist:'A & B',artist_links:[{text:'A',id:11},{text:' & '},{text:'B',id:12}]}
  state.infoAction('album');state.infoAction('artist:12');if(!offline)assert.deepEqual(calls.slice(-2),[['route','/albums/album%2Fa'],['route','/artists/12']])
 }
 const info=await src('features/playback/components/TrackInfoPanel.vue');assert.match(text,/<TrackInfoPanel[^>]*:info-actions="infoActions"[^>]*@select="infoAction"/);assert.match(info,/<UiActionMenu v-if="infoActions.length"/);assert.doesNotMatch(info,/<TrackCollectionActions|管理 FLAC<\/RouterLink>/)
})

test('blur preference defaults off, persists and enables the four playback layouts',async()=>{
 const theme=await src('shared/styles/theme.js'),settings=await src('features/settings/SettingsView.vue'),view=await src('features/playback/PlaybackView.vue'),backdrop=await src('features/playback/components/PlaybackBackdrop.vue')
 const preference=theme.slice(theme.indexOf('export const coverBlur'),theme.indexOf('const media=')).replace('export const','const')
 const data=new Map();let save
 const storage={getItem:key=>data.get(key)??null,setItem:(key,value)=>data.set(key,value)}
 const init=()=>new Function('ref','watch','localStorage',preference+'\nreturn coverBlur')(ref,(_,fn)=>save=fn,storage)
 assert.equal(init().value,false);save(true);assert.equal(init().value,true);save(false);assert.equal(init().value,false)
 assert.match(settings,/label="封面模糊背景"[\s\S]*v-model="coverBlur"/);assert.equal(((view+await src('features/playback/components/TrackCreditsPanel.vue')+await src('features/playback/components/NowPlayingPanel.vue')).match(/<PlaybackBackdrop v-if="coverBlur&&t.cover"/g)||[]).length,4)
 assert.match(backdrop,/<Cover :cover="cover" alt=""/);assert.match(backdrop,/pointer-events:none/);assert.match(backdrop,/object-fit:cover/);assert.match(backdrop,/transform:translate/);assert.match(backdrop,/blur\(32px\)/);assert.match(backdrop,/\.cover-empty\)\{display:none/)
})


test('lyrics extension preserves mobile menu and desktop trigger, and scopes results to the selected track',async()=>{
 const text=await src('features/playback/components/LyricTools.vue'),dialog=await src('extensions/netease_lyrics/OnlineLyricsDialog.vue')
 for(const enabled of [false,true]){
  const props={track:{id:'a'},floating:true,follow:true,items:[{key:'translation'},{key:'favorite'},{key:'playlist'}]},calls=[]
  let available=enabled,changed,dispose,request
  const active=ref(null),extensions={active,actions:mount=>registeredActions(available?['netease_lyrics']:[],mount),
   open:(action,context,result,dismiss)=>{request={action,context,result,dismiss};active.value=request;calls.push(['search',context.trackId])},
   close:()=>{const old=active.value;active.value=null;old?.dismiss()}}
  const t=instantiate(text,{computed,watch:(_,fn)=>changed=fn,onBeforeUnmount:fn=>dispose=fn,defineProps:()=>props,defineEmits:()=> (...args)=>calls.push(args),useExtensions:()=>extensions,Mount,Globe:'Globe',Puzzle:'Puzzle',LocateFixed:'LocateFixed'},'{menuItems,favorite,select,lyricExtensions,openAction}')
  const key='netease_lyrics:search'
  assert.deepEqual(t.menuItems.value.map(x=>x.key),[...(enabled?[key]:[]),'translation','playlist']);assert.equal(t.favorite.value.key,'favorite')
  assert.ok(!t.menuItems.value.some(x=>x.key==='follow'));props.follow=false;assert.ok(!t.menuItems.value.some(x=>x.key==='follow'))
  if(enabled){t.select(key);assert.equal(request.action.label,'在线搜索');assert.equal(request.action.icon,'Globe');request.result({lines:[]});assert.deepEqual(calls,[['search','a'],['apply',{lines:[]},'netease_lyrics']]);active.value=null}
  t.select('translation');assert.deepEqual(calls.at(-1),['select','translation'])
  props.floating=false;assert.deepEqual(t.menuItems.value.map(item=>item.key),['translation','playlist']);t.select(t.favorite.value.key);assert.deepEqual(calls.at(-1),['select','favorite']);props.items=props.items.filter(item=>item.key!=='favorite');assert.equal(t.favorite.value,undefined)
  if(enabled){
   t.openAction(t.lyricExtensions.value[0]);const stale=request;props.track={id:'b'};changed();assert.equal(active.value,null);stale.result({lines:['stale']});assert.equal(calls.filter(c=>c[0]==='apply').length,1)
   t.openAction(t.lyricExtensions.value[0]);assert.equal(request.context.trackId,'b');dispose();assert.equal(active.value,null)
  }
  available=false;assert.deepEqual(t.lyricExtensions.value,[])
 }
 assert.match(dialog,/onMounted\(start\)/);assert.match(dialog,/onBeforeUnmount\(\(\)=>\{serial\+\+;controller.abort\(\)\}\)/)
 assert.match(text,/v-if="!floating"[\s\S]*class="btn lyric-extension-trigger"/);assert.match(text,/\.lyric-follow\.active,\.lyric-favorite\.active,\.lyric-toolbar\.floating \.lyric-follow\.active,\.lyric-toolbar\.floating \.lyric-favorite\.active\{color:var\(--accent\);background:color-mix\(in srgb,var\(--surface2\) \d+%,transparent\)\}/)
 assert.match(text,/class="lyric-favorite" :active="favorite.checked"/);assert.match(text,/\.lyric-favorite\.active :deep\(\.ic\)\{fill:currentColor\}/)
 const view=await src('features/playback/PlaybackView.vue'),menu=await src('shared/ui/UiActionMenu.vue')
 assert.match(view,/:is\(\.lyric-follow,\.lyric-favorite\):not\(\.active\)\)\{background:color-mix\(in srgb,var\(--surface2\) 38%,transparent\)\}/);assert.match(view,/:is\(\.lyric-follow,\.lyric-favorite\):not\(\.active\):hover/);assert.doesNotMatch(text,/border-color:color-mix\(in srgb,var\(--accent\)/)
 assert.match(await src('features/playback/components/TrackInfoPanel.vue'),/<UiActionMenu v-if="infoActions.length" outlined/);assert.match(menu,/\.action-menu-anchor\.outlined :deep\(\.icon-btn\)/)
 assert.match(view,/\.with-cover-blur :deep\(\.quality-line \.pill:not\(\.accent-pill\)\)/);assert.match(await src('features/playback/components/PlaybackBackdrop.vue'),/width:max\(112%,calc\(100% \+ 128px\)\)/)
})

test('online lyrics dialog retains search, preview, conflict refresh, save and cancellation over dispatch',async()=>{
 const text=await src('extensions/netease_lyrics/OnlineLyricsDialog.vue'),calls=[],emitted=[];let start,dispose,conflict=true,late
 const local={keyword:'Local - Song',directory:'/lyrics',filename:'Song.lrc',existing:'old'}
 const item={id:'42',artist:'Artist',title:'Song',album:'Album'},preview={text:'fixture',lines:[{time_ms:1000,text:'原文',translation:'译文'}],metadata:{version:'7'}}
 const dispatch=async(id,action,params,signal)=>{
  calls.push({id,action,params,signal})
  if(action==='online-context')return local
  if(action==='search'){if(late)return late;return {items:[item]}}
  if(action==='preview')return preview
  if(action==='check-update')return {state:'available',old_version:7,new_version:8,preview}
  if(action==='save'){if(conflict){const e=new Error('conflict');e.status=409;throw e}return {...preview,mode:'directory'}}
 }
 const make=()=>instantiate(text,{ref,computed,onMounted:f=>start=f,onBeforeUnmount:f=>dispose=f,defineProps:()=>({context:{trackId:'track / a',artist:'Local',title:'Song'}}),defineEmits:()=> (...a)=>emitted.push(a),dispatch,ID:'netease_lyrics'},'{keyword,results,candidate,context,error,overwrite,canSave,choose,update,temporary,save,search}')
 const vm=make();await start();assert.equal(vm.keyword.value,local.keyword);assert.deepEqual(vm.results.value,[item]);assert.deepEqual(calls.map(c=>c.action),['online-context','search']);assert.ok(calls.every(c=>c.id==='netease_lyrics'&&c.params.trackId==='track / a'))
 await vm.choose(item);assert.deepEqual(vm.candidate.value,preview);assert.equal(vm.canSave.value,false);vm.temporary();assert.deepEqual(emitted.at(-1),['result',{...preview,sourceLabel:'在线歌词 · 临时使用'}])
 vm.overwrite.value=true;await vm.save();assert.equal(vm.error.value,'conflict');assert.equal(vm.overwrite.value,false);assert.equal(calls.at(-1).action,'online-context')
 await vm.update();assert.deepEqual(vm.candidate.value,preview);conflict=false;vm.overwrite.value=true;await vm.save();assert.equal(emitted.at(-1)[1].mode,'directory');assert.equal(calls.at(-1).params.expected,'old')
 let resolve;late=new Promise(r=>resolve=r);const pending=vm.search();dispose();assert.equal(calls.at(-1).signal.aborted,true);resolve({items:[{id:'stale'}]});await pending;assert.deepEqual(vm.results.value,[])
})


test('page counts share the title row and English captions follow the page type',async()=>{
 const library=await src('features/library/LibraryView.vue'),folders=await src('features/folders/FoldersView.vue'),playlist=await src('features/collections/PlaylistsView.vue'),downloads=await src('features/offline/DownloadsView.vue'),playback=await src('features/playback/PlaybackView.vue')
 const mode=ref('albums'),defs=library.slice(library.indexOf('const headingEnglish='),library.indexOf('const q=computed'))
 const {headingEnglish,headingUnit}=new Function('computed','mode',defs+'return {headingEnglish,headingUnit}')(computed,mode)
 for(const [key,label,unit] of [['albums','ALBUM','张'],['artists','ARTIST','位'],['sources','SOURCE','类'],['tracks','TRACK','首'],['favorites','FAVORITES','首']]){mode.value=key;assert.equal(headingEnglish.value,label);assert.equal(headingUnit.value,unit)}
 assert.match(library,/<h1>{{heading}}<\/h1><span v-if="!busy\|\|total" class="track-heading-count">{{total}} {{headingUnit}}/);assert.doesNotMatch(library,/YOUR MUSIC COLLECTION|{{total}} 项/)
 assert.match(folders,/<h1>文件目录<\/h1><span v-if="root&&\(allSearch\?\(!pendingCount\|\|count\):!busy&&!err\)" class="track-heading-count">{{count}} 项/);assert.doesNotMatch(folders,/class="folder-count"/)
 assert.match(playlist,/<h1>{{id\?\(pl\?\.name\|\|'歌单详情'\):'我的歌单'}}<\/h1><span v-if="!id\|\|pl" class="track-heading-count"/);assert.match(downloads,/<h1>下载<\/h1><span class="track-heading-count">{{records.length}} 首/);assert.match(downloads,/<h2>已下载<\/h2><span class="track-heading-count">{{filtered.length}} 首/)
 assert.match(playback,/<PlaybackQueuePanel :queue-length="p.queue.length"/);assert.match(await src('features/playback/components/PlaybackQueuePanel.vue'),/<h1>播放队列<\/h1><span class="track-heading-count">{{queueLength}} 首/)
 assert.match(await src('features/settings/SettingsView.vue'),/class="eyebrow">SETTINGS/);assert.match(await src('app/MenuView.vue'),/class="eyebrow">MORE/)
 const tools=await src('features/playback/components/LyricTools.vue');assert.match(tools,/\.lyric-follow,\.lyric-favorite,\.lyric-toolbar:not\(\.floating\) :deep\(\.action-menu-anchor>\.icon-btn\)\{width:34px;height:34px/);assert.match(tools,/background:var\(--media-glass-bg\)/);assert.match(tools,/backdrop-filter:var\(--media-glass-filter\)/);assert.match(await src('shared/styles/ui.css'),/--media-glass-bg:rgba\(25,31,38,\.32\)/)
})


test('playback navigation shares the breadcrumb row and preserves inspected track links',async()=>{
 const view=await src('features/playback/PlaybackView.vue'),css=await src('shared/styles/runtime.css')
 assert.match(view,/<div class="playback-heading"><div class="breadcrumb">[\s\S]*<nav class="playback-switcher"[\s\S]*:to="playbackLink\(r,tab\[0\]\)"[\s\S]*:aria-label="tab\[1\]"/);assert.doesNotMatch(view,/class="subtabs"/)
 assert.match(css,/grid-template-rows:auto minmax\(0,1fr\);gap:10px/);assert.match(css,/\.playback-switcher \.router-link-exact-active/);assert.match(css,/\.playback-panel\.is-now-playing,\.playback-panel\.is-lyrics,\.playback-panel\.is-credits\{scrollbar-gutter:auto/)
})
test('top bar follows routes and collection headings retain counts and capacity',async()=>{
 const app=await src('app/App.vue'),download=await src('features/offline/DownloadsView.vue'),library=await src('features/library/LibraryView.vue')
 const r={path:'/albums',params:{}},l={playlists:[{id:'p',name:'My Playlist'}]},groups=[{items:[['/albums','专辑'],['/artists','艺术家'],['/downloads','下载'],['/lyrics','同步歌词'],['/playlists','我的歌单']]}]
 const code=app.slice(app.indexOf('const pageTitle='),app.indexOf('const storage='))
 const title=new Function('computed','r','l','groups','extensions',code+'return pageTitle')(computed,r,l,ref(groups),{pages:()=>registeredPages(['demo','flac_manager'])})
 for(const [path,value] of [['/albums','专辑'],['/albums/a','专辑'],['/artists','艺术家'],['/artists/7','艺术家'],['/downloads','下载'],['/lyrics','同步歌词'],['/playlists/p','My Playlist'],['/flac-manager','管理 FLAC'],['/menu','更多'],['/extensions/demo/track-info','Demo · 曲目信息页面']]){r.path=path;r.params.id='p';assert.equal(title.value,value)}
 assert.match(await src('app/shell/ShellHeader.vue'),/<b :title="pageTitle">{{pageTitle}}<\/b>/);assert.match(download,/管理已缓存到浏览器的音乐/);assert.match(download,/{{filtered.length}} 首 · {{fileSize\(filteredBytes\)}}/);assert.match(download,/总计 {{fileSize\(used\)}}/);assert.match(library,/聆听你收藏的音乐/)
})


test('album menu retains all original actions and uses the current album route',async()=>{
 const text=await src('features/library/LibraryView.vue'),section=text.slice(text.indexOf("const albumActions="),text.indexOf('async function action(kind)'))
 const route={params:{id:'a'}},busy=ref(false),items=ref([{id:'1'}]),calls=[],router={push:value=>calls.push(['route',value])},action=key=>calls.push(['action',key])
 for(const downloads of [null,{}]){
  const {albumActions,albumAction}=new Function('computed','busy','items','route','router','action','downloads','ListStart','ListPlus','Plus','Download','FileAudio','albumExtensionActions','extensions','album','Puzzle','Pencil','editingAlbum',section+'return {albumActions,albumAction}')(computed,busy,items,route,router,action,downloads,'ListStart','ListPlus','Plus','Download','FileAudio',ref(registeredActions(['flac_manager'],Mount.ALBUM_ACTIONS)),{open:(a,c)=>calls.push(['extension',a.key,a.pageContext(c)])},ref(null),'Puzzle','Pencil',ref(''))
  assert.deepEqual(albumActions.value.map(x=>x.key),downloads?['next','queue','playlist','download','edit-meta','flac_manager:album']:['next','queue','playlist','edit-meta','flac_manager:album'])
  if(downloads){assert.equal(albumActions.value.find(x=>x.key==='download').disabled,false);busy.value=true;assert.equal(albumActions.value.find(x=>x.key==='download').disabled,true);busy.value=false;items.value=[];assert.equal(albumActions.value.find(x=>x.key==='download').disabled,true);items.value=[{id:'1'}]}
  calls.length=0;albumAction('queue');albumAction('playlist');if(downloads)albumAction('download');route.params.id='b';albumAction('flac_manager:album');assert.deepEqual(calls,[['action','queue'],['action','playlist'],...(downloads?[['action','download']]:[]),['extension','flac_manager:album',{scope:'album',album:'b'}]])
 }
 const template=text.slice(text.indexOf('<template><section'),text.indexOf('<template v-else><div class="section-head"'))
 assert.match(template,/<UiActionMenu :key="route.params.id" outlined :items="albumActions"/)
 assert.match(template,/<div class="section-title album-track-toolbar"><h2>曲目<\/h2><TrackFilterMenu show-favorite :favorite-only="favoriteOnly" :sort="sort" :sort-options="sortOptions" @change="setFilter"/)
 assert.doesNotMatch(template,/collection-filter|flac-manage-entry|<UiCheckbox|<UiSelect/)
})

test('mobile playback header spacing applies to all four detail views',async()=>{
 const css=await src('shared/styles/runtime.css'),view=await src('features/playback/PlaybackView.vue')
 assert.match(css,/\.live-app\.playback-view-active \.main\{padding:8px 14px 16px\}/)
 assert.match(css,/\.live-app\.playback-view-active \.playback-view\{gap:6px\}/)
 assert.doesNotMatch(css,/\.main:has\(#lyrics\)|#lyrics\.playback-view/)
 assert.match(view,/class="playback-heading"/)
})

test('FLAC validation values retain order and distinguish alternatives',async()=>{
 const view=await src('extensions/mora_tag_validator/StructureValidation.vue'),info=await src('extensions/flac_manager/FileInformation.vue')
 const fn=new Function(view.slice(view.indexOf('function validationValue('),view.indexOf('</script>'))+'return validationValue')()
 assert.equal(fn({name:'Padding length',actual:8600,expected:[40,8604,8618,8648,8662]}),8600)
 assert.equal(fn({name:'Padding length',expected:[40,8604,8618]},true),'40 / 8604 / 8618')
 assert.equal(fn({name:'Tag structure',actual:['ARTIST','uuid1'],expected:['ARTIST','uuid1','uuid2']}),'ARTIST → uuid1')
 assert.equal(fn({name:'Tag structure',expected:[['ARTIST','uuid1'],['ARTIST','uuid2']]},true),'ARTIST → uuid1 / ARTIST → uuid2')
 assert.equal(fn({name:'Metadata block order',actual:[0,4,6,1]}),'0 → 4 → 6 → 1')
 assert.equal(fn({name:'Padding length',actual:0}),0)
 assert.equal(fn({name:'Padding length',actual:null}),'—')
 assert.match(view,/:class="c.passed===true\?'passed':c.passed===false\?'failed':'unknown'"/)
 assert.match(info,/passed:checks.verification.status==='verified',failed:checks.verification.status==='failed'/)
 assert.match(info,/@click="calculate\(false\)">计算校验和/)
})


test('FLAC validation displays failure details only and aligns PCM results',async()=>{
 const view=await src('extensions/mora_tag_validator/StructureValidation.vue'),info=await src('extensions/flac_manager/FileInformation.vue'),css=await src('extensions/flac_manager/manager.css')
 const manager=await src('extensions/flac_manager/FlacManagerView.vue'),host=await src('extensions/ExtensionHost.vue')
 assert.match(manager,/v-for="action in validationActions"[^>]+@click="openValidation\(action\)"/)
 assert.match(manager,/extensions\?\.actions\(FLAC_VALIDATION_MOUNT\)/);assert.doesNotMatch(manager,/Structure Validation|snapshot\.mora|validationOpen/)
 assert.match(host,/descriptionKey/)
 const section=view.slice(view.indexOf('<ul class="fm-validation">'),view.indexOf('</ul>',view.indexOf('<ul class="fm-validation">')))
 assert.match(section,/<li v-for="c in result.checks"/);assert.match(section,/class="fm-validation-heading"[\s\S]*c.passed===true\?'PASS':c.passed===false\?'FAIL':'N\/A'/)
 assert.match(section,/<div v-if="c.passed===false" class="fm-validation-values">[\s\S]*Actual:[\s\S]*validationValue\(c\)[\s\S]*Expected:[\s\S]*validationValue\(c,true\)/)
 assert.doesNotMatch(section,/<dl|<dt|<dd/);assert.match(css,/\.fm-validation-heading\{display:flex;align-items:center;justify-content:space-between/);assert.match(css,/\.fm-tool-dialog \.kv>\.fm-pcm-row\{align-items:center\}/);assert.match(css,/\.fm-pcm-result\{display:flex;justify-content:flex-end;align-items:center;flex-wrap:wrap/)
 assert.match(info,/<div class="fm-pcm-row"><dt>PCM verification<\/dt>/);assert.doesNotMatch(css,/\.fm-result\.pill\{[^}]*align-self:start/)
})

test('artist cover uses the shared context menu at the pointer with no visible trigger',async()=>{
  const text=await src('shared/ui/UiActionMenu.vue'),calls=[];let dismiss
  const link={focus:()=>calls.push('focus link')},first={focus:()=>calls.push('focus item')}
  const menu=instantiate(text,{ref,nextTick:async()=>{},onBeforeUnmount:()=>{},useId:()=>1,watch:()=>{},defineProps:()=>({items:[]}),defineEmits:()=> (...a)=>calls.push(a),listenForMenuDismiss:x=>{dismiss=x;return ()=>{}},window:{innerHeight:640,addEventListener(){},removeEventListener(){}},document:{documentElement:{clientWidth:320},activeElement:first}},'{anchor,popup,opened,position,contextMenu,select}')
  menu.anchor.value={querySelector:()=>null,closest:()=>link,contains:()=>false}
  menu.popup.value={scrollHeight:110,querySelectorAll:()=>[first],contains:()=>false}
  menu.contextMenu({clientX:312,clientY:630});await Promise.resolve()
  assert.ok(menu.opened.value);assert.equal(menu.position.value.left,'128px');assert.equal(menu.position.value.bottom,'15px')
  menu.select({key:'upload'});assert.equal(menu.opened.value,false);assert.deepEqual(calls.at(-1),['select','upload']);assert.ok(calls.includes('focus link'))
  const artist=await src('features/library/components/ArtistCard.vue'),view=await src('features/library/LibraryView.vue')
  assert.match(artist,/<template #context><span class="artist-avatar"><Cover/);assert.doesNotMatch(artist,/<IconButton|@click="select/);assert.match(view,/<ArtistCard v-for=/)
  const props={artist:{id:7,name:'A / B',custom_avatar:false}},actions=[],requests=[]
  const state=instantiate(await src('features/library/components/ArtistActions.vue'),{ref,computed,defineProps:()=>props,defineEmits:()=>e=>actions.push(e),useLibrary:()=>({notify(){},fail(e){throw e}}),useExtensions:()=>null,query:o=>new URLSearchParams(o).toString(),api:async(...a)=>requests.push(a),Upload:'upload',Download:'download',Trash2:'delete',Star:'star',StarOff:'star-off',FormData,document:{createElement:()=>({click(){actions.push('download')}})}},'{actions,select,change,remove,picker,deleting}')
  assert.deepEqual(state.actions.value.map(a=>a.key),['pin','upload']);state.picker.value={click:()=>actions.push('picker')};state.select('upload');assert.deepEqual(actions,['picker'])
  const file=new File(['test'],'image.png',{type:'image/png'});await state.change({target:{files:[file],value:'image.png'}});assert.equal(requests[0][0],'/artists/7/avatar');assert.equal(requests[0][1],'POST');assert.equal(requests[0][2].get('image').name,'image.png')
  props.artist.custom_avatar=true;assert.deepEqual(state.actions.value.map(a=>a.key),['pin','upload','original','delete']);state.select('delete');assert.equal(state.deleting.value,true);assert.equal(requests.length,1);await state.remove();assert.equal(requests[1][1],'DELETE');assert.equal(state.deleting.value,false)
})

test('API helper sends multipart with browser-generated boundaries and preserves JSON contracts',async()=>{
  const {api}=await import('../frontend/src/core/http/api.js');const old=globalThis.fetch,calls=[]
  try{
    globalThis.fetch=async (...args)=>{calls.push(args);return {ok:true,status:200,json:async()=>({ok:true})}}
    const form=new FormData();form.append('image',new Blob(['test']),'a.png')
    await api('/artists/7/avatar','POST',form);await api('/settings','PUT',{x:1})
    assert.equal(calls[0][1].body,form);assert.equal(calls[0][1].headers['Content-Type'],undefined);assert.equal(calls[0][1].headers['X-Resonance-Request'],'1')
    assert.equal(calls[1][1].headers['Content-Type'],'application/json');assert.equal(calls[1][1].body,'{"x":1}')
  }finally{globalThis.fetch=old}
})


test('artist pins reuse the context menu, persist explicit state, and show only the pinned star',async()=>{
  const artist=await src('features/library/components/ArtistCard.vue'),requests=[],events=[]
  const props={artist:{id:7,name:'A / B',custom_avatar:false,pinned:false}}
  const state=instantiate(await src('features/library/components/ArtistActions.vue'),{ref,computed,defineProps:()=>props,defineEmits:()=>e=>events.push(e),useLibrary:()=>({notify(){},fail(e){throw e}}),useExtensions:()=>null,query:o=>new URLSearchParams(o).toString(),api:async(...a)=>requests.push(a),Upload:'upload',Download:'download',Trash2:'delete',Star:'star',StarOff:'star-off'},'{actions,select,busy}')
  assert.equal(state.actions.value[0].label,'置顶');await state.select('pin')
  assert.deepEqual(requests[0],['/artists/7/pin','PUT',{pinned:true}]);assert.deepEqual(events,['changed'])
  props.artist.pinned=true;assert.equal(state.actions.value[0].label,'取消置顶');await state.select('pin')
  assert.deepEqual(requests[1],['/artists/7/pin','PUT',{pinned:false}]);assert.equal(events.length,2)
  state.busy.value=true;await state.select('pin');assert.equal(requests.length,2)
  state.busy.value=false;props.role='composer';props.artist.pinned=false;await state.select('pin');assert.deepEqual(requests[2],['/composers/7/pin','PUT',{pinned:true}]);props.artist.pinned=true;await state.select('pin');assert.deepEqual(requests[3],['/composers/7/pin','PUT',{pinned:false}])
  assert.match(artist,/<ArtistActions :artist="artist" :role="role"/);assert.match(await src('features/library/ArtistDetailView.vue'),/:role="composer\?'composer':'artist'"/)
  assert.match(artist,/v-if="artist.pinned" class="artist-pin"/);assert.match(artist,/\.artist-pin\{[^}]*position:absolute;right:3%;bottom:3%[^}]*pointer-events:none/)
  assert.match(artist,/RouterLink :to="\{path:\(role==='composer'\?'\/composers\/':'\/artists\/'\)/);assert.match(artist,/:is="touchLink\?'div':'a'" class="artist-card" :href="touchLink\?undefined:href"/);assert.match(artist,/@click="navigate" @keydown.enter.self="touchLink&&navigate\(\$event\)"/)
})

test('artist rule settings preserve literal separators and use the shared save flow',async()=>{
 const text=await src('features/settings/components/ArtistRulesSettings.vue'),events=[],errors=[]
 const config={separators:[' & '],protected_names:['MYTH & ROID'],aliases:{'Jay Chou':'周杰伦'}}
 const state=instantiate(text,{ref,watch:(get,fn)=>fn(get()),defineProps:()=>({config}),defineEmits:()=> (...a)=>events.push(a),useLibrary:()=>({fail:e=>errors.push(e.message)})},'{separators,protectedNames,aliases,save}')
 state.separators.value.push('、','');state.aliases.value.push({source:'周杰倫',target:'周杰伦'});state.save()
 assert.deepEqual(events[0],['save',{separators:[' & ','、'],protected_names:['MYTH & ROID'],aliases:{'Jay Chou':'周杰伦','周杰倫':'周杰伦'}}])
 state.aliases.value.push({source:'Jay Chou',target:'Other'});state.save();assert.equal(events.length,1);assert.equal(errors.length,1)
 const view=await src('features/library/LibraryView.vue'),menu=await src('shared/ui/TrackFilterMenu.vue')
 assert.match(view,/params.artist_id=route.query.artist_id/);assert.match(view,/artistName.value=page.composer_name\|\|page.artist_name/);assert.match(menu,/choose\('artist_id',''\)/)
})

test('folder failure controls retry both panes through one shared request and preserve rows',async()=>{
 const {createFolderLoader,createFolderSearch,folderSearchScope}=await import('../frontend/src/features/folders/folder-data.js')
 const viewText=await src('features/folders/FoldersView.vue'),nodeText=await src('features/folders/components/FolderNode.vue')
 const provided=new Map(),requests=[],route={path:'/folders',query:{root:'r'}},root={id:'r',name:'Streaming',online:false},l={revision:1,stats:{roots:[root]}}
 let fail=true
 const rows=[{name:'Album',rel:'Album',directory:true}]
 const loader=createFolderLoader(async(id,path)=>{requests.push([id,path]);if(fail)throw new Error('文件或目录不可访问');return rows})
 const trackedRef=initial=>{let value=initial;const listeners=[];return {listeners,get value(){return value},set value(next){value=next;listeners.forEach(f=>f(next))}}}
 const watch=(source,fn,options)=>{if(source?.listeners)source.listeners.push(fn);if(options?.immediate)fn(Array.isArray(source)?source.map(s=>typeof s==='function'?s():s.value):typeof source==='function'?source():source.value)}
 const shared={ref:trackedRef,computed,watch,createFolderLoader:()=>loader,createFolderSearch,folderSearchScope,useLibrary:()=>l}
 const view=instantiate(viewText,{...shared,useRoute:()=>route,useRouter:()=>({}),usePlayer:()=>({}),provide:(k,v)=>provided.set(k,v),onMounted:()=>{},onUnmounted:()=>{},getWorkspace:()=>({}),useExtensions:()=>null},'{items,err,busy,load,retry,retrySignal}')
 const node=instantiate(nodeText,{...shared,defineProps:()=>({root,path:'',selectedRoot:'r',selectedPath:''}),defineEmits:()=>()=>{},inject:(k,fallback)=>provided.get(k)??fallback,onBeforeUnmount:()=>{}},'{children,error,busy,load,retry}')
 const settle=()=>new Promise(resolve=>setImmediate(resolve))
 await settle();assert.equal(requests.length,1);assert.equal(view.err.value,'文件或目录不可访问');assert.equal(node.error.value,view.err.value)
 view.retry();assert.equal(view.busy.value,true);await settle();assert.equal(requests.length,2);assert.ok(node.error.value&&view.err.value)
 fail=false;node.retry();await settle();assert.equal(requests.length,3);assert.deepEqual(view.items.value,rows);assert.deepEqual(node.children.value,rows);assert.equal(view.err.value,'');assert.equal(node.error.value,'')
 // A failed refresh with existing rows keeps both rendered lists intact.
 l.revision++;fail=true;await Promise.all([view.load(),node.load()]);assert.equal(requests.length,4);assert.deepEqual(view.items.value,rows);assert.deepEqual(node.children.value,rows);assert.ok(view.err.value&&node.error.value)
 fail=false;view.retry();await settle();assert.equal(requests.length,5);assert.equal(view.err.value,'');assert.equal(node.error.value,'')
 // A retry from a different directory must not reload the selected pane.
 view.retrySignal.value={rootId:'other',path:''};await settle();assert.equal(requests.length,5)
 assert.match(nodeText,/v-if="error&&open"[\s\S]*class="icon-btn node-retry"[\s\S]*@click.stop="retry"/);assert.doesNotMatch(nodeText,/class="plain-button node-hint"/)
 assert.match(viewText,/class="file-list"[\s\S]*class="folder-error-state"[\s\S]*root.online===false\?'音乐库离线':'加载失败'[\s\S]*{{err}}[\s\S]*@click="retry"/)
 assert.match(viewText,/v-if="!allSearch&&!busy&&!items.length&&!err" class="empty-state"[^>]*>\{\{searchTerm\?'没有匹配结果':'目录为空'\}\}/)
})


test('global scan lives beside search, directory menu and saved settings row use exact scopes',async()=>{
 const app=await src('app/shell/ShellHeader.vue'),library=await src('features/library/LibraryView.vue'),playlist=await src('features/collections/PlaylistsView.vue'),folder=await src('features/folders/FoldersView.vue'),settings=await src('features/settings/SettingsView.vue')
 assert.match(app,/<UiSearchField[^>]*\/><\/div><IconButton v-if="!offline" class="global-scan"[\s\S]*?@click="l.start\(\).catch\(l.fail\)"/)
 assert.doesNotMatch(library,/l.start\(/);assert.doesNotMatch(playlist,/l.start\(/)
 assert.match(folder,/v-if="!menu.track" :disabled="l.scan.running" @click="scanFolder"[\s\S]*?扫描该目录[\s\S]*?扫描该音乐库/)
 assert.match(settings,/<IconButton :icon="RefreshCw"[\s\S]*?@click="scanRoot\(root\)"\/><button class="btn"[^>]*@click="cfg.roots.splice/)
 const calls=[],l={scan:{running:false},stats:{roots:[{path:'/music',id:'r'}]},start:async(...a)=>calls.push(a),fail:e=>assert.fail(e.message)},menu=ref(null),busy=ref(false)
 const scanFolder=new Function('l','menu','closeMenu',folder.slice(folder.indexOf('async function scanFolder()'),folder.indexOf('function closeMenu()'))+';return scanFolder')(l,menu,()=>{menu.value=null})
 menu.value={root:'r',path:'A/B'};await scanFolder();menu.value={root:'r',path:''};await scanFolder();menu.value={root:'r',path:'a.flac',track:{id:'t'}};await scanFolder()
 const scanRoot=new Function('l','busy',settings.slice(settings.indexOf('function savedRoot('),settings.indexOf('const lyricOptions='))+';return scanRoot')(l,busy)
 await scanRoot({path:'/unsaved'});await scanRoot({path:'/music'});l.scan.running=true;await scanRoot({path:'/music'})
 assert.deepEqual(calls,[[false,{root:'r',folder:'A/B'}],[false,{root:'r'}],[false,{root:'r'}]])
})


test('manual merge is isolated from the existing related menu and requires explicit selection',async()=>{
 const text=await src('features/library/components/TrackMergeDialog.vue'),table=await src('features/library/components/TrackTable.vue'),settings=await src('features/settings/SettingsView.vue')
 assert.match(table,/v-if="getWorkspace\(\).online&&menu.t.available===0" @click="openMerge"/);assert.match(table,/function openAvailableVersions\(\)\{const m=menu.value,button=trigger;if\(m&&button\)openMenu/)
 assert.match(settings,/TrackMergeDialog v-if="invalidOpen&&getWorkspace\(\).online"/)
 const calls=[],a={id:'old',album:'A',disc:1,track:1,offset_ms:12,saved_track_meta:{meta:{},sources:{}}},b={id:'new',album:'A',disc:1,track:1,offset_ms:24,saved_track_meta:{meta:{},sources:{}}};let closed=false
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({sourceId:'old'}),defineEmits:()=>()=>closed=true,useLibrary:()=>({refresh:async()=>calls.push('refresh'),notify:()=>{},fail:()=>{}}),query:p=>new URLSearchParams(p).toString(),api:async(path,method,data)=>{calls.push([path,method,data]);if(method==='POST')return b;if(path.endsWith('/related'))return [{id:'other'},b];return {source:a,target:path.includes('target=')?b:null,signature:'merge-token'}}},'{openSource,select,merge,rows,target,choice,conflict,error}')
 await state.openSource('old');assert.equal(state.rows.value[0].id,'new');assert.equal(state.target.value,null);await state.merge();assert.ok(!calls.some(c=>c[1]==='POST'))
 await state.select('new');assert.equal(state.conflict.value,true);await state.merge();assert.ok(!calls.some(c=>c[1]==='POST'))
 state.choice.value='target';await state.merge();assert.deepEqual(calls.find(c=>c[1]==='POST')[2],{target:'new',offsets:[12,24],offset_choice:'target',metadata_preview:[a.saved_track_meta,b.saved_track_meta],metadata_choice:null,signature:'merge-token',album_choice:null,album_metadata_choice:null});assert.equal(closed,true)
})

test('unavailable management keeps page selection, filters and explicit confirmed removal',async()=>{
 const dialog=await src('features/library/components/TrackMergeDialog.vue'),table=await src('features/library/components/TrackTable.vue'),remove=await src('features/library/components/TrackRemoveDialog.vue')
 assert.match(table,/v-if="getWorkspace\(\).online&&menu.t.available===0" @click="openRemove"/)
 assert.match(dialog,/一键清除/);assert.match(dialog,/移除所选/);assert.match(dialog,/TrackRemoveDialog v-if="removal"/)
 const calls=[],rows=[{id:'a'},{id:'b'}], counts={all:3,personal:1,empty:2}
 const state=instantiate(dialog,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({}),defineEmits:()=>()=>{},useLibrary:()=>({}),query:p=>new URLSearchParams(p).toString(),api:async(path)=>{calls.push(path);return {items:path.includes('offset=100')?[{id:'c'}]:rows,total:101,counts}}},'{list,toggle,togglePage,setPersonal,selected,openRemoval,removal,personalFilter,removed,page}')
 await state.list();state.togglePage(true);assert.deepEqual(state.selected.value,['a','b']);await state.list(1);state.toggle('c',true);assert.deepEqual(state.selected.value,['a','b','c']);state.openRemoval(state.selected.value.slice());assert.deepEqual(state.removal.value.ids,['a','b','c']);await state.removed(['c']);assert.deepEqual(state.selected.value,['a','b']);assert.equal(state.page.value,1);await state.setPersonal('empty');assert.deepEqual(state.selected.value,[]);assert.ok(calls.at(-1).includes('personal=empty'));state.openRemoval(null);assert.equal(state.removal.value.ids,null)
 const req=[],emits=[],plan={ids:['a'],personal:1,signature:'remove-token',safe_only:true,protected:2,offline:0,uncertain:0}
 const confirm=instantiate(remove,{ref,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({ids:null}),defineEmits:()=> (...a)=>emits.push(a),useLibrary:()=>({refresh:async()=>{},notify:()=>{},fail:()=>{}}),api:async(path,method,data)=>{req.push([path,method,data]);return path.endsWith('/preview')?plan:{removed:1}}},'{preview,remove,plan,error}')
 await confirm.remove();assert.equal(req.length,0);await confirm.preview();assert.equal(req.length,1);assert.deepEqual(req[0][2],{ids:null});await confirm.remove();assert.deepEqual(req[1][2],{ids:['a'],safe_only:true,personal:1,signature:'remove-token'});assert.deepEqual(emits,[['removed',['a']],['close']])
})


test('dialog checkbox retains shared horizontal layout and removal copy is concise',async()=>{
 const css=await src('shared/styles/ui.css'),remove=await src('features/library/components/TrackRemoveDialog.vue')
 assert.match(css,/\.ui-checkbox\{display:inline-flex;align-items:center/)
 assert.match(css,/\.ui-dialog-content label:where\(:not\(\.ui-checkbox\)\)\{display:grid/)
 assert.doesNotMatch(remove,/清理全部符合条件的失效记录，不限当前筛选或页码。|只移除索引及关联数据，音乐文件和 Offline 下载不变。/)
 assert.match(remove,/相关收藏、歌单引用、播放记录、歌词偏移、曲目元数据等将一并删除/)
})

test('same-file alias is offered without automatically selecting or merging it',async()=>{
 const text=await src('features/library/components/TrackMergeDialog.vue'),calls=[]
 const a={id:'old',album:'A',disc:1,track:1},b={id:'new',album:'B',disc:1,track:1}
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({sourceId:'old'}),defineEmits:()=>()=>{},useLibrary:()=>({}),useExtensions:()=>null,api:async(path,method)=>{calls.push([path,method]);return {source:a,target:null,same_file_targets:[b]}}},'{openSource,rows,target}')
 await state.openSource('old');assert.deepEqual(state.rows.value,[b]);assert.equal(state.target.value,null);assert.equal(calls.length,1)
})

test('shared dialog dismisses only a complete outside pointer gesture',async()=>{
 const text=await src('shared/ui/UiDialog.vue'),calls=[],props={busy:false}
 const d=instantiate(text,{ref,watch:()=>{},nextTick:async()=>{},onBeforeUnmount:()=>{},useId:()=>1,defineProps:()=>props,defineEmits:()=> (...a)=>calls.push(a)},'{el,pointerDown,pointerUp,backdrop,resetBackdrop,close}')
 const dialog={getBoundingClientRect:()=>({left:100,right:700,top:100,bottom:500})};d.el.value=dialog
 const outside={target:dialog,clientX:30,clientY:200,pointerId:1,isPrimary:true,button:0}
 const inside={...outside,target:{},clientX:200}
 d.pointerDown(inside);d.pointerUp(outside);d.backdrop(outside);assert.equal(calls.length,0)
 d.pointerDown(outside);d.pointerUp(inside);d.backdrop(outside);assert.equal(calls.length,0)
 d.pointerDown(outside);d.resetBackdrop();d.pointerUp(outside);d.backdrop(outside);assert.equal(calls.length,0)
 d.pointerDown(outside);d.pointerUp({...outside,pointerId:2});d.backdrop(outside);assert.equal(calls.length,0)
 props.busy=true;d.pointerDown(outside);d.pointerUp(outside);d.backdrop(outside);assert.equal(calls.length,0)
 props.busy=false;d.pointerDown(outside);d.pointerUp(outside);d.backdrop(outside);assert.deepEqual(calls,[['update:modelValue',false]])
 assert.match(text,/@pointerdown="pointerDown"/);assert.match(text,/@click.self="backdrop"/)
})

test('shared thin scrollbars use the original main-page theme colors, including dialogs',async()=>{
 const css=await src('shared/styles/ui.css'),dark=await src('shared/styles/dark.css'),light=await src('shared/styles/light.css')
 assert.match(css,/\*\{scrollbar-width:thin;scrollbar-color:var\(--scrollbar-thumb\) transparent\}/)
 assert.match(css,/::-webkit-scrollbar\{width:6px;height:6px\}/)
 assert.match(dark,/--scrollbar-thumb:#353b43/);assert.match(light,/--scrollbar-thumb:#c8cdd6/)
 for(const theme of [dark,light])assert.match(theme,/\.filters\{[^}]*scrollbar-width:none/)
})

test('desktop search expands inside the toolbar while mobile retains its popup',async()=>{
 const app=await src('app/shell/ShellHeader.vue')
 assert.match(app,/class="global-search" :class="\{'search-open':searchOpen\}"/)
 assert.match(app,/@media\(min-width:741px\)\{[\s\S]*?\.global-search\.search-open>\.icon-btn\{display:none\}[\s\S]*?\.live-app \.global-search \.live-search\{position:static;/)
 assert.match(app,/@media\(max-width:740px\)\{[^\n]*\.live-app \.global-search \.live-search\{position:absolute;/)
 assert.match(await src('app/shell/search-state.js'),/function showSearch\(\)\{[^}]*searchInput\.value\?\.focus\(\)/)
})

test('split play owns a real menu wrapper instead of passing styling classes to a fragment',async()=>{
 const split=await src('shared/ui/PlayMenu.vue')
 assert.match(split,/<span class="play-split-menu">\s*<UiActionMenu\b[^>]*\/>\s*<\/span>/)
 assert.doesNotMatch(split,/<UiActionMenu\b[^>]*\bclass=/)
 assert.match(split,/\.play-split-menu :deep\(\.action-menu-anchor\)\{[^}]*height:100%/)
 assert.match(split,/\.play-split-menu :deep\(\.icon-btn:not\(:disabled\):hover\)/)
})

test('directory menu highlight distinguishes the originating pane from navigation selection',async()=>{
 const view=await src('features/folders/FoldersView.vue'),node=await src('features/folders/components/FolderNode.vue'),menu=ref(null),props={root:{id:'r'},path:'B',selectedRoot:'r',selectedPath:'A'}
 const code=node.slice(node.indexOf("const contextMenu=inject('folderContext'"),node.indexOf('const open=ref('))
 const {contextTarget}=new Function('inject','computed','props',code+'\nreturn {contextTarget}')(()=>menu,computed,props)
 assert.equal(Boolean(contextTarget.value),false);menu.value={origin:'tree',root:'r',path:'B'};assert.equal(contextTarget.value,true);menu.value={origin:'row',root:'r',path:'B'};assert.equal(contextTarget.value,false);menu.value={origin:'tree',root:'other',path:'B'};assert.equal(contextTarget.value,false);menu.value=null;assert.equal(Boolean(contextTarget.value),false)
 assert.match(view,/provide\('folderContext',menu\)/);assert.match(view,/function closeMenu\(\)\{menu.value=null\}/);assert.match(node,/:class="\{chosen:selected,'context-target':contextTarget\}"/);assert.match(view,/menu\?\.origin==='row'&&menu.root===group.rootId&&menu.path===f.rel/)
})

test('download refresh only clears read errors and ignores stale successes and failures',async()=>{
 const text=await src('features/offline/DownloadsView.vue'),pending=[]
 const vm=instantiate(text,{ref,shallowRef:ref,inject:()=>null,artistCreditLookupKey,computed,watch:()=>{},onMounted:()=>{},useRouter:()=>({}),usePlayer:()=>({}),useLibrary:()=>({}),useDownloads:()=>({state:{jobs:[]},busy:()=>false}),isOffline:()=>false,list:()=>new Promise((resolve,reject)=>pending.push({resolve,reject})),remove:async()=>{throw Error('delete failed')}},'{refresh,readError,error,records,requestDelete,confirmDelete}')
 const first=vm.refresh();pending[0].reject(Error('read failed'));await first;assert.equal(vm.readError.value,'read failed')
 vm.requestDelete(['a']);await vm.confirmDelete();assert.equal(vm.error.value,'delete failed')
 const old=vm.refresh(),newer=vm.refresh();const rows=[{id:'b',track:{title:'B'},bytes:1}];pending[2].resolve(rows);await newer;pending[1].reject(Error('stale failure'));await old;assert.deepEqual(vm.records.value,rows);assert.equal(vm.readError.value,'');assert.equal(vm.error.value,'delete failed')
 const stale=vm.refresh(),latest=vm.refresh();pending[4].resolve([]);await latest;pending[3].resolve(rows);await stale;assert.deepEqual(vm.records.value,[])
})

test('track navigation uses actual album and distinct artist IDs, preserves existing table columns and never targets offline',async()=>{
 const track={album_id:'album/a',artist:'A & B & A',artist_links:[{text:'A',id:7},{text:' & '},{text:'B',id:8},{text:' & '},{text:'A',id:7}]}
 assert.equal(trackAlbumTarget(track),'/albums/album%2Fa');assert.deepEqual(trackArtistTargets(track).map(x=>[x.label,x.to]),[['转到艺术家 · A','/artists/7'],['转到艺术家 · B','/artists/8']]);assert.equal(trackAlbumTarget(track,false),null);assert.deepEqual(trackArtistTargets(track,false),[]);assert.equal(trackAlbumTarget({album:'Only name'}),null);assert.deepEqual(trackArtistTargets({...track,artist_links:[{text:'wrong',id:7}]}),[])
 const table=await src('features/library/components/TrackTable.vue'),downloads=await src('features/offline/DownloadsView.vue');assert.match(table,/<AlbumCredit :name="t.album" :to="albumTarget\(t\)"\/>/);assert.match(table,/<RouterLink v-for="target in artistTargets"/);assert.match(downloads,/<AlbumCredit :name="record.track.album" :to="albumTarget\(record\)"\/>/);const credit=await src('features/library/components/AlbumCredit.vue');assert.match(credit,/<RouterLink v-if="to" class="album-credit-link" :to="to" @click.stop>{{name}}/);assert.match(credit,/<template v-else>{{name}}<\/template>/);assert.doesNotMatch(table,/<th[^>]*>专辑<\/th>/);assert.doesNotMatch(downloads,/<th[^>]*>专辑<\/th>/);assert.match(table,/only="favorite"/)
})

test('mobile follow is external alongside favorite; clearing a queue requires no confirmation',async()=>{
 const tools=await src('features/playback/components/LyricTools.vue'),queue=await src('features/playback/components/PlaybackQueuePanel.vue');assert.match(tools,/<IconButton class="lyric-follow" :icon="LocateFixed" :active="follow" :aria-pressed="follow"[^>]*@click="emit\('toggle-follow'\)"/);assert.doesNotMatch(tools,/key:'follow'/);assert.match(tools,/\.lyric-toolbar\.floating \.lyric-follow,\.lyric-toolbar\.floating \.lyric-favorite,/);assert.match(queue,/:disabled="!queueLength" :title="queueLength&&index>=0\?'清空队列并停止播放':'清空队列'" @click="emit\('reset'\)"/);assert.doesNotMatch(queue,/UiDialog|confirm\(/)
})

import test from 'node:test'
import assert from 'node:assert/strict'
import {src,script,instantiate,ref,computed} from '../fixtures/ui-action-fixture.mjs'
import {trackAlbumTarget,trackArtistTargets} from '../../../frontend/src/features/library/track-navigation.js'
import {Mount} from '../../../frontend/src/extensions/extension-contracts.js'
import {loadExtensions,registeredActions,registeredPages} from '../../../frontend/src/extensions/registry.js'
import {extensionEntries} from '../fixtures/extension-fixture.mjs'
await loadExtensions(await extensionEntries())

test('cover uses separate shuffle and repeat controls, sharing the same Store as the bottom player',async()=>{
 const text=await src('features/playback/components/PlayerControls.vue')
 assert.equal((text.match(/@click="p.toggleShuffle\(\)"/g)||[]).length,1)
 assert.equal((text.match(/@click="p.cycleRepeat\(\)"/g)||[]).length,1)
 assert.match(text,/:active="p.shuffle"/);assert.match(text,/:active="p.repeat!=='off'"/);assert.match(text,/p.repeat==='one'\?Repeat1:Repeat/)
 assert.doesNotMatch(text,/UiActionMenu|modeIcon|slot name="leading"/)
})


test('download and cover retain compact actions, both lyric layouts use shared tools',async()=>{
 const downloads=await src('features/offline/DownloadsView.vue'),view=await src('features/playback/PlaybackView.vue'),menu=await src('shared/ui/UiActionMenu.vue'),tools=await src('features/playback/components/LyricTools.vue')
 assert.doesNotMatch(downloads,/switchMode|进入 Offline|返回 Online/);assert.match(downloads,/<UiActionMenu :items="bulkActions"/)
 const cover=await src('features/playback/components/NowPlayingPanel.vue');assert.match(view,/<NowPlayingPanel[^>]*@playlist="l.choose\(\[t\]\)"/);assert.match(cover,/<PlayerControls large\/>/);assert.match(cover,/<div class="now-actions">[\s\S]*<TrackCollectionActions :track="t" link only="favorite"/)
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
  assert.deepEqual(state.infoActions.value.map(x=>x.key),offline?[]:['playlist','album','artist:11','artist:12','flac_manager:track']);state.lyricAction('favorite');state.infoAction('playlist');state.infoAction('flac_manager:track');assert.equal(calls.length,offline?0:3)
  if(!offline)assert.deepEqual(calls[2],['extension','flac_manager:track',{scope:'track',id:'a'}])
  l.favoriteBusy.a=true;state.lyricAction('favorite');assert.equal(calls.length,offline?0:3)
  t.value={id:'b',codec:'FLAC',available:0};assert.ok(!state.infoActions.value.some(x=>x.key==='flac_manager:track'));state.infoAction('flac_manager:track');assert.equal(calls.length,offline?0:3)
  t.value={id:'c',codec:'AAC',available:1};assert.ok(!state.infoActions.value.some(x=>x.key==='flac_manager:track'));assert.ok(!state.infoActions.value.some(x=>x.to))
  t.value={id:'d',codec:'FLAC',available:1,album_id:'album/a',artist:'A & B',artist_links:[{text:'A',id:11},{text:' & '},{text:'B',id:12}]}
  state.infoAction('album');state.infoAction('artist:12');if(!offline)assert.deepEqual(calls.slice(-2),[['route','/albums/album%2Fa'],['route','/artists/12']])
 }
 const info=await src('features/playback/components/TrackInfoPanel.vue');assert.match(text,/<TrackInfoPanel[^>]*:info-actions="infoActions"[^>]*@select="infoAction"/);assert.match(info,/<UiActionMenu v-if="infoActions.length"/);assert.match(info,/<TrackCollectionActions :track="t" compact only="favorite"\/><UiActionMenu/);assert.doesNotMatch(info,/管理 FLAC<\/RouterLink>/)
})


test('blur preference defaults off, persists and enables the four playback layouts',async()=>{
 const theme=await src('shared/styles/theme.js'),settings=await src('features/settings/SettingsView.vue'),view=await src('features/playback/PlaybackView.vue'),backdrop=await src('features/playback/components/PlaybackBackdrop.vue')
 const preference=theme.slice(theme.indexOf('export const coverBlur'),theme.indexOf('const media=')).replace('export const','const')
 const data=new Map();let save
 const storage={getItem:key=>data.get(key)??null,setItem:(key,value)=>data.set(key,value)}
 const init=()=>new Function('ref','watch','localStorage',preference+'\nreturn coverBlur')(ref,(_,fn)=>save=fn,storage)
 assert.equal(init().value,false);save(true);assert.equal(init().value,true);save(false);assert.equal(init().value,false)
 assert.match(settings,/label="封面模糊背景"[\s\S]*v-model="coverBlur"/);assert.equal(((view+await src('features/playback/components/TrackCreditsPanel.vue')+await src('features/playback/components/NowPlayingPanel.vue')).match(/<PlaybackBackdrop v-if="coverBlur&&t.cover"/g)||[]).length,4)
 assert.match(backdrop,/<Cover :cover="cover" alt=""/);assert.match(backdrop,/pointer-events:none/);assert.match(backdrop,/\.cover-empty\)\{display:none/)
})



test('mobile follow is external alongside favorite; clearing a queue requires no confirmation',async()=>{
 const tools=await src('features/playback/components/LyricTools.vue'),queue=await src('features/playback/components/PlaybackQueuePanel.vue');assert.match(tools,/<IconButton class="lyric-follow" :icon="LocateFixed" :active="follow" :aria-pressed="follow"[^>]*@click="emit\('toggle-follow'\)"/);assert.doesNotMatch(tools,/key:'follow'/);assert.match(tools,/\.lyric-toolbar\.floating \.lyric-follow,\.lyric-toolbar\.floating \.lyric-favorite,/);assert.match(queue,/:disabled="!queueLength"/);assert.match(queue,/@click="emit\('reset'\)"/);assert.doesNotMatch(queue,/UiDialog|confirm\(/)
})

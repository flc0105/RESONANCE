import test from 'node:test'
import assert from 'node:assert/strict'
import {src,script,instantiate,ref,computed} from '../fixtures/ui-action-fixture.mjs'
import {trackAlbumTarget,trackArtistTargets} from '../../../frontend/src/features/library/track-navigation.js'
import {Mount} from '../../../frontend/src/extensions/extension-contracts.js'
import {loadExtensions,registeredActions,registeredPages} from '../../../frontend/src/extensions/registry.js'
import {extensionEntries} from '../fixtures/extension-fixture.mjs'
await loadExtensions(await extensionEntries())

test('UI entry points retain playlist operations and distinguish stale references',async()=>{
  const playlist=await src('features/collections/PlaylistsView.vue'),track=await src('features/library/components/TrackTable.vue'),favorites=await src('features/library/LibraryView.vue'),signal=await src('features/playback/components/SignalPathPanel.vue'),downloads=await src('features/offline/DownloadsView.vue')
  assert.match(playlist,/<UiActionMenu outlined :items="actions"/);for(const key of ['queue','cache','edit','delete'])assert.match(playlist,new RegExp("key:'"+key+"'"));assert.doesNotMatch(playlist,/class="hero-actions playlist-actions"/)
  assert.match(track,/v-if="t.available!==0&&t.related_count>0"/);assert.match(track,/v-if="menu.t.available===0&&menu.t.related_count>0"/);assert.match(track,/openAvailableVersions/);assert.match(track,/<TrackCollectionActions :track="t" compact only="favorite"\/>/);assert.match(track,/menuAction\('playlist'\)/)
  assert.match(signal,/step\[1\]==='OUTPUT'&&isCurrent/);assert.match(signal,/refresh-output/)
  assert.match(downloads,/<table class="tracks">/);assert.match(downloads,/<UiActionMenu :items="rowActions\(record\)"/);assert.match(downloads,/<DownloadTasks :jobs="tasks"/)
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
 assert.match(template,/<div class="section-title album-track-toolbar"><h2>曲目<\/h2><div class="track-toolbar-actions"><TrackFilterMenu show-favorite :favorite-only="favoriteOnly" :sort="sort" :sort-options="sortOptions" @change="setFilter"\/><TrackDisplaySettings scope="album"\/><\/div><\/div>/)
 assert.doesNotMatch(template,/collection-filter|flac-manage-entry|<UiCheckbox|<UiSelect/)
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
 const state=instantiate(text,{ref,watch:(get,fn)=>fn(get()),defineProps:()=>({config,saveRules:async value=>{events.push(['save',value]);return true}}),useLibrary:()=>({fail:e=>errors.push(e.message)})},'{separators,protectedNames,aliases,save}')
 state.aliases.value.push({source:'周杰倫',target:'周杰伦'});await state.save(state.aliases.value)
 assert.deepEqual(events[0],['save',{aliases:{'Jay Chou':'周杰伦','周杰倫':'周杰伦'}}])
 state.aliases.value.push({source:'Jay Chou',target:'Other'});await state.save(state.aliases.value);assert.equal(events.length,1);assert.equal(errors.length,1)
 const view=await src('features/library/LibraryView.vue'),menu=await src('shared/ui/TrackFilterMenu.vue')
 assert.match(view,/params.artist_id=route.query.artist_id/);assert.match(view,/artistName.value=page.composer_name\|\|page.artist_name/);assert.match(menu,/choose\('artist_id',''\)/)
})

test('separator and protected-name dialogs share a draft editor and preserve save and cancel semantics',async()=>{
 const text=await src('features/settings/components/ArtistRulesSettings.vue'),events=[],errors=[]
 const config={separators:[' & ','、'],protected_names:['A & B'],aliases:{One:'Target'}}
 const props={config,busy:false,saveRules:async value=>{events.push(['save',value]);return true}};let updateConfig
 const state=instantiate(text,{ref,watch:(get,fn)=>{updateConfig=()=>fn(get());updateConfig()},defineProps:()=>props,defineEmits:()=> (...a)=>events.push(a),useLibrary:()=>({fail:e=>errors.push(e.message)})},'{separators,protectedNames,aliases,listOpen,listKind,listDraft,openList,saveList}')
 state.openList('separators');assert.equal(state.listOpen.value,true);state.listDraft.value.splice(0,1);state.listOpen.value=false
 assert.deepEqual(state.separators.value,[' & ','、']);assert.equal(events.length,0)
 state.openList('protected_names');assert.deepEqual(state.listDraft.value,['A & B']);state.listDraft.value.push('  New & Name  ',' ')
 props.busy=true;await state.saveList();assert.equal(events.length,0);assert.equal(state.listOpen.value,true);props.busy=false
 await state.saveList();assert.equal(state.listOpen.value,false);assert.deepEqual(events[0],['save',{protected_names:['A & B','New & Name']}])
 state.openList('separators');state.listDraft.value.splice(1,1,' / ','');const submit=props.saveRules;props.saveRules=async()=>false;await state.saveList();assert.equal(state.listOpen.value,true);props.saveRules=submit;await state.saveList();assert.deepEqual(events[1],['save',{separators:[' & ',' / ']}])
 props.config=structuredClone(config);updateConfig();state.openList('separators');assert.deepEqual(state.listDraft.value,config.separators)
 assert.equal(errors.length,0);assert.match(text,/<UiDialog v-model="listOpen"/);assert.match(text,/@click="openList\('separators'\)"/);assert.match(text,/@click="openList\('protected_names'\)"/)
 const panel=text.split('</SettingsPanel>')[0];assert.doesNotMatch(panel,/<input|class="artist-rule-list"/);assert.equal((panel.match(/class="rule-entry"/g)||[]).length,3)
})

test('global merge dialog edits a separate draft and retains the existing explicit merge save',async()=>{
 const text=await src('features/settings/components/ArtistRulesSettings.vue'),events=[],errors=[]
 const config={separators:[' & '],protected_names:['A & B'],aliases:{One:'Target',Two:'Other'}}
 const props={config,busy:false,saveRules:async value=>{events.push(['save',value]);return true}}
 const state=instantiate(text,{ref,watch:(get,fn)=>fn(get()),defineProps:()=>props,defineEmits:()=> (...a)=>events.push(a),useLibrary:()=>({fail:e=>errors.push(e.message)})},'{aliases,mergeOpen,mergeDraft,mergeSearch,mergeMatches,openMerge,filterMerge,addMerge,save}')
 state.openMerge();assert.equal(state.mergeOpen.value,true);state.mergeDraft.value[0].target='Discard';state.mergeOpen.value=false;assert.equal(state.aliases.value[0].target,'Target');assert.equal(events.length,0)
 state.openMerge();state.mergeSearch.value='target';state.filterMerge();assert.equal(state.mergeMatches.value.length,1);state.mergeDraft.value[0].target='Renamed';assert.ok(state.mergeMatches.value.includes(state.mergeDraft.value[0]));state.addMerge();assert.equal(state.mergeSearch.value,'');assert.equal(state.mergeMatches.value,null)
 state.mergeDraft.value.at(-1).source='Third';await state.save(state.mergeDraft.value);assert.equal(events.length,0);assert.equal(state.mergeOpen.value,true);assert.equal(errors.length,1)
 state.mergeDraft.value.at(-1).target='Target';props.busy=true;await state.save(state.mergeDraft.value);assert.equal(events.length,0);props.busy=false
 await state.save(state.mergeDraft.value);assert.equal(state.mergeOpen.value,false);assert.deepEqual(events[0],['save',{aliases:{One:'Renamed',Two:'Other',Third:'Target'}}])
 assert.match(text,/<UiDialog v-model="mergeOpen" title="归并艺术家"/);assert.doesNotMatch(text,/ArtistAliasDialog|useArtistAliases/)
 assert.match(await src('features/library/components/ArtistAliasDialog.vue'),/title="管理别名"/)
})



test('track navigation uses actual album and distinct artist IDs, preserves existing table columns and never targets offline',async()=>{
 const track={album_id:'album/a',artist:'A & B & A',artist_links:[{text:'A',id:7},{text:' & '},{text:'B',id:8},{text:' & '},{text:'A',id:7}]}
 assert.equal(trackAlbumTarget(track),'/albums/album%2Fa');assert.deepEqual(trackArtistTargets(track).map(x=>x.to),['/artists/7','/artists/8']);assert.equal(trackAlbumTarget(track,false),null);assert.deepEqual(trackArtistTargets(track,false),[]);assert.equal(trackAlbumTarget({album:'Only name'}),null);assert.deepEqual(trackArtistTargets({...track,artist_links:[{text:'wrong',id:7}]}),[])
 const table=await src('features/library/components/TrackTable.vue'),downloads=await src('features/offline/DownloadsView.vue');assert.match(table,/<AlbumCredit :name="t.album" :to="albumTarget\(t\)"\/>/);assert.match(table,/<RouterLink v-for="target in artistTargets"/);assert.match(downloads,/<AlbumCredit :name="record.track.album" :to="albumTarget\(record\)"\/>/);const credit=await src('features/library/components/AlbumCredit.vue');assert.match(credit,/<RouterLink v-if="to" class="album-credit-link" :to="to" @click.stop>{{name}}/);assert.match(credit,/<template v-else>{{name}}<\/template>/);assert.doesNotMatch(table,/<th[^>]*>专辑<\/th>/);assert.doesNotMatch(downloads,/<th[^>]*>专辑<\/th>/);assert.match(table,/only="favorite"/)
})


import {metadataChanges} from '../../../frontend/src/features/metadata/metadata-changes.js'
import '../fixtures/metadata-catalog.mjs'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {readFeatureSource,featureScript} from '../fixtures/feature-page-fixture.mjs'
import {settingsTabs,settingsSection,settingsLocation,openSettingsSection} from '../../../frontend/src/app/settings-navigation.js'
import {playlistTracks,trackSortOptions,favoriteSortOption} from '../../../frontend/src/features/library/track-sort.js'
import {trackFields} from '../../../frontend/src/features/metadata/metadata-fields.js'
import {acceptedMetadataEdits} from '../../../frontend/src/features/metadata/accepted-edits.js'
import {EditOperation} from '../../../frontend/src/features/metadata/metadata-editor.js'
import {resetTrack,trackValues,editTrack} from '../../../frontend/src/features/metadata/track-draft.js'

const read=file=>readFile(new URL('../../../frontend/src/'+file,import.meta.url),'utf8')
const ref=value=>({value}),computed=fn=>({get value(){return typeof fn==='function'?fn():fn.get()},set value(value){fn.set(value)}})
const factory=text=>text.replace(/^import .*\n/gm,'').replace(/^export function /gm,'function ')
const make=(source,deps,expression)=>new Function(...Object.keys(deps),source+'\nreturn '+expression)(...Object.values(deps))

test('playlist page retains request-generation ownership and per-page filter state',async()=>{
 const pending=[],r={params:{id:'one'}},l={favorites:[],counts:{}},p={}
 const view=await readFeatureSource('features/collections/PlaylistsView.vue')
 const args={ref,computed,watch:()=>{},useRoute:()=>r,useRouter:()=>({}),useLibrary:()=>l,usePlayer:()=>p,getWorkspace:()=>({}),browserStorage:()=>null,readListFilters:()=>({}),saveListFilters:()=>{},playlistTracks,trackSortOptions,favoriteSortOption,api:path=>new Promise(resolve=>pending.push({path,resolve}))}
 const vm=make(featureScript(view),args,'{load,pl,id,sort,setFilter,visible}')
 const old=vm.load();r.params.id='two';const current=vm.load()
 assert.deepEqual(pending.map(x=>x.path),['/playlists/one','/playlists/two'])
 pending[1].resolve({id:'two',items:[{id:'b',title:'B'}]});await current
 pending[0].resolve({id:'one',items:[{id:'a'}]});await old
 assert.equal(vm.pl.value.id,'two');assert.deepEqual(vm.visible.value.map(x=>x.id),['b'])
 vm.setFilter('sort','title');const next=make(featureScript(view),args,'{sort,pl}');assert.equal(next.sort.value,'');assert.equal(next.pl.value,null)
})

test('settings saves scoped drafts and keeps independent post-save effects',async()=>{
 const source=factory(await read('features/settings/settings-page.js')),calls=[],events=[];let mount,requireConfirmation=true,fail=false
 let current={libraries:[{path:'/music',name:'Music',enabled:true}],lyrics:{directory:'',priority:['sidecar_lrc','directory_lrc','tag','metadata']},artwork:{priority:'directory'},streaming:{default_quality:'original'},artist_rules:{separators:[';'],protected_names:[],aliases:{}}}
 const l={saveLibraries: libraries=>api('/settings','PATCH',{libraries}),refresh:async()=>events.push('refresh'),start:async()=>events.push('scan'),notify:()=>events.push('notify'),fail:e=>events.push(e.message),stats:{libraries:[]},scan:{running:false}},player={refreshPreferences:async()=>events.push('streaming')}
 const api=async(path,method,data)=>{calls.push([path,method,structuredClone(data)]);if(!method)return structuredClone(current);if(fail)throw Error('failed');const key=Object.keys(data)[0];if(key==='artist_rules'&&requireConfirmation){requireConfirmation=false;return {merge_plan:{signature:'sig'}}}current[key]=key==='artist_rules'?{...current[key],...data[key]}:data[key];return structuredClone(current)}
 const vm=make(source,{ref,computed,onMounted:fn=>mount=fn,api,l,player},'useSettingsPage({l,player,online:true})');await mount()
 assert.equal(vm.canSave('libraries'),false);vm.cfg.value.libraries[0].name='Unsaved root';vm.cfg.value.lyrics.directory='/lyrics';assert.equal(vm.canSave('lyrics'),true)
 await vm.save('lyrics');assert.deepEqual(calls.at(-1),['/settings','PATCH',{lyrics:{directory:'/lyrics',priority:['sidecar_lrc','directory_lrc','tag','metadata']}}]);assert.equal(current.libraries[0].name,'Music');assert.equal(vm.cfg.value.libraries[0].name,'Unsaved root');assert.deepEqual(events,['notify']);assert.equal(vm.canSave('libraries'),true);assert.equal(vm.canSave('lyrics'),false)
 events.length=0;await vm.saveArtistRules({aliases:{A:'B'}});assert.equal(vm.mergePlan.value.signature,'sig');assert.deepEqual(events,[]);assert.equal(vm.canSave('libraries'),false)
 vm.mergeChoices.value={one:2};await vm.confirmArtistMerge();assert.deepEqual(calls.at(-1)[2],{artist_rules:{aliases:{A:'B'}},artist_merge:{signature:'sig',choices:{one:2}}});assert.deepEqual(events,['notify','refresh']);assert.equal(vm.cfg.value.libraries[0].name,'Unsaved root');assert.equal(vm.mergePlan.value,null)
 requireConfirmation=true;await vm.saveArtistRules({separators:['/']});vm.cancelArtistMerge();assert.deepEqual(vm.cfg.value.artist_rules.separators,[';']);assert.equal(vm.mergePlan.value,null)
 l.scan.running=true;assert.equal(vm.canSave('libraries'),false);const count=calls.length;await vm.save('libraries');assert.equal(calls.length,count);l.scan.running=false
 events.length=0;await vm.save('libraries');assert.deepEqual(events,['notify','refresh']);assert.equal(vm.canSave('libraries'),false)
 events.length=0;vm.cfg.value.streaming.default_quality='aac320';await vm.save('streaming');assert.deepEqual(events,['notify','streaming'])
 events.length=0;vm.cfg.value.artwork.priority='embedded';await vm.save('artwork');assert.deepEqual(events,['notify','scan'])
 fail=true;vm.cfg.value.lyrics.directory='/failed';assert.equal(await vm.save('lyrics'),false);assert.equal(vm.canSave('lyrics'),true);assert.equal(current.lyrics.directory,'/lyrics')
})

test('settings navigation resolves supported sections and preserves mounted panels',async()=>{
 const source=await read('features/settings/SettingsView.vue')
 for(const online of [true,false]){
   const tabs=settingsTabs(online);assert.deepEqual(tabs.map(t=>t.id),online?['playback','library','appearance','extensions','account']:['playback','appearance','account'])
   for(const tab of tabs){assert.equal(settingsSection(tab.id,online),tab.id);assert.deepEqual(settingsLocation(tab.id),{path:'/settings',query:{section:tab.id}});assert.ok(source.includes(`v-show="activeTab==='${tab.id}'" id="settings-panel-${tab.id}" role="tabpanel" aria-labelledby="settings-tab-${tab.id}"`))}
   assert.equal(settingsSection(undefined,online),'playback');assert.equal(settingsSection(['library'],online),'playback');assert.equal(settingsSection('unknown',online),'playback')
 }
 assert.equal(settingsSection('library',false),'playback');assert.throws(()=>settingsLocation('unknown'))
 assert.match(source,/route.query.section/);assert.match(source,/router.push\(settingsLocation\(section\)\)/);assert.match(source,/<UiTabs v-model="activeTab" :items="tabs" id-prefix="settings"/)
 assert.match(source,/<NativePlaybackSettings v-if="visible.server"/);assert.match(source,/<CacheSettings v-if="visible.cache"/)
 assert.match(source,/title="音乐库索引"[\s\S]*title="同步歌词"[\s\S]*title="专辑封面"[\s\S]*<ArtistRulesSettings/)
 assert.match(source,/@click="confirmArtistMerge"/);assert.match(source,/@click="save\('libraries'\)"/);assert.match(source,/@click="scanLibrary\(library\)"/)
 assert.match(await read('features/playback/components/PlaybackOutputMenu.vue'),/openSettingsSection\(router,'playback'\)/)
})

test('settings shortcuts open the exact tab and repeated shortcut returns to the header',()=>{
 const calls=[],router={currentRoute:{value:{path:'/settings',query:{section:'library'}}},push:target=>calls.push(target)}
 openSettingsSection(router,'playback',()=>calls.push('scroll'));assert.deepEqual(calls,[settingsLocation('playback')])
 router.currentRoute.value.query.section='playback';openSettingsSection(router,'playback',()=>calls.push('scroll'));assert.equal(calls.at(-1),'scroll')
 router.currentRoute.value={path:'/albums',query:{section:'playback'}};openSettingsSection(router,'playback',()=>calls.push('scroll'));assert.deepEqual(calls.at(-1),settingsLocation('playback'))
})

test('settings controls follow draft mode, real player capabilities and workspace',async()=>{
 const source=factory(await read('features/settings/settings-page.js')),visibility=make(source,{ref,computed,onMounted:()=>{},api:()=>{}},'settingsVisibility')
 const player={playbackTarget:'browser',fadeControl:{},qualityControl:{}}
 const context={online:true,draftMode:'browser',player,cacheSettings:{}}
 assert.deepEqual(visibility(context),{server:true,fade:true,quality:true,cache:true})
 assert.deepEqual(visibility({...context,draftMode:'native'}),{server:true,fade:false,quality:false,cache:true})
 player.playbackTarget='native';assert.deepEqual(visibility(context),{server:true,fade:false,quality:false,cache:true})
 player.playbackTarget='browser';player.qualityControl=null;assert.deepEqual(visibility({...context,online:false,cacheSettings:null}),{server:false,fade:true,quality:false,cache:false})
})

test('transcoding status uses common setting rows without changing cache actions',async()=>{
 const source=await read('features/settings/components/StreamingSettings.vue'),calls=[],events=[];let mount
 const response={bytes:0,files:0,running:0,queued:0,protected:0,ffmpeg:true,ffprobe:true}
 const vm=make(featureScript(source),{ref,onMounted:fn=>mount=fn,defineProps:()=>({config:{}}),defineEmits:()=>()=>{},usePlayer:()=>({}),useLibrary:()=>({notify:m=>events.push(m),fail:e=>assert.fail(e.message)}),qualityOptions:[],api:async(...a)=>{calls.push(a);return response}},'{stats,working,refresh}')
 await mount();assert.equal(vm.stats.value,response);assert.equal(vm.working.value,false);await vm.refresh(true)
 assert.deepEqual(calls,[['/cache/audio','GET'],['/cache/audio','DELETE']]);assert.deepEqual(events,['未使用缓存已清理'])
 assert.match(source,/<SettingField label="转码缓存"[^>]*>[\s\S]*stats.running[\s\S]*stats.queued[\s\S]*stats.protected/)
 assert.match(source,/<SettingField label="转码环境"[^>]*>[\s\S]*FFmpeg Ready[\s\S]*FFmpeg \/ FFprobe 未就绪/);assert.doesNotMatch(source,/class="stream-cache-status"/)
})

test('administrator settings keep credentials local, validate confirmation and clear only after successful save',async()=>{
 const source=factory(await read('features/settings/admin-settings.js')),calls=[],errors=[],notices=[],events=[];let fail=true
 const l={fail:e=>errors.push(e.message),notify:m=>notices.push(m)},api=async(...args)=>{calls.push(args);if(fail)throw Error('denied')}
 const vm=make(source,{ref,api,l,window:{dispatchEvent:e=>events.push(e.type)},Event},'useAdminSettings(l)')
 vm.changing.value=true;vm.currentPassword.value='old';vm.newPassword.value='new';vm.confirmation.value='other';await vm.updatePassword();assert.equal(calls.length,0);assert.equal(errors.length,1)
 vm.confirmation.value='new';await vm.updatePassword();assert.equal(errors.at(-1),'denied');assert.equal(vm.currentPassword.value,'old');assert.equal(vm.passwordBusy.value,false)
 fail=false;await vm.updatePassword();assert.deepEqual(calls.at(-1),['/password','POST',{current_password:'old',new_password:'new'}]);assert.equal(vm.currentPassword.value,'');assert.equal(vm.newPassword.value,'');assert.equal(vm.confirmation.value,'');assert.equal(vm.changing.value,false);assert.equal(notices.length,1)
 await vm.logout();assert.deepEqual(events,['auth-expired'])
})

test('track metadata draft loads once, preserves explicit overlays and ignores a disposed editor response',async()=>{
 const source=factory(await read('features/metadata/track-metadata-draft.js')),tab=ref('tracks'),clearTracks=ref(false);let alive=true,requests=0,resolve
 const load=()=>{requests++;return new Promise(done=>resolve=done)}
 const create=()=>make(source,{ref,computed,trackFields,metadataChanges,tab,clearTracks,load,isAlive:()=>alive},'useTrackMetadataDraft({tab,clearTracks,load,isAlive})')
 const vm=create();vm.trackField.value='genre';const pending=vm.loadTracks();await vm.loadTracks();assert.equal(requests,1)
 const rows=[{id:'a',disc:1,tag_meta:{genre:['Tag A']}},{id:'b',disc:2,tag_meta:{genre:['Tag B']}},{id:'c',tag_meta:{genre:['Tag C']}}]
 resolve(rows);await pending;assert.equal(vm.trackLoaded.value,true);assert.equal(vm.multiDisc.value,true)
 resetTrack(vm.trackRows.value[0],'genre');editTrack(vm.trackRows.value[1],'genre',[])
 assert.deepEqual(vm.trackRows.value.map(t=>trackValues(t,'genre')),[[],[],[]]);assert.deepEqual(vm.trackChanges.value.map(t=>[t.id,t.meta.genre]),[['b',[]]])
 await vm.loadTracks();assert.equal(requests,1)
 const late=create(),promise=late.loadTracks();alive=false;resolve(rows);await promise;assert.deepEqual(late.trackRows.value,[]);assert.equal(late.trackLoaded.value,false)
})

test('standard editor validates extension edits without accepting unknown fields, rows or sources',()=>{
 const set=(scope,field,value,source,trackId)=>({scope,field,operation:EditOperation.SET,value,source,trackId})
 const valid=set('album','genre',['Rock'],'custom'),blank=set('album','genre',[' '],'custom'),wrong=set('album','genre',['Rock'],' '),unknown=set('album','not-a-field','x','custom')
 assert.deepEqual(acceptedMetadataEdits({edits:[valid,blank,wrong,unknown]},'album',null,new Map()),[valid])
 const track=set('track','genre',['A'],'custom','a'),foreign=set('track','genre',['B'],'custom','b'),other=set('track','lyricist',['B'],'custom','a'),clear={scope:'track',field:'genre',operation:EditOperation.CLEAR,trackId:'a'}
 assert.deepEqual(acceptedMetadataEdits({edits:[valid,track,foreign,other,clear]},'track','genre',new Map([['a',{}]])),[track,clear])
})

test('playback panel adapters retain a single owner for actions, data and lyric scroll references',async()=>{
 const view=await read('features/playback/PlaybackView.vue'),queue=await read('features/playback/components/PlaybackQueuePanel.vue'),credits=await read('features/playback/components/TrackCreditsPanel.vue'),info=await read('features/playback/components/TrackInfoPanel.vue'),signal=await read('features/playback/components/SignalPathPanel.vue')
 assert.match(view,/<PlaybackQueuePanel[^>]*:queue-length="p.queue.length"[^>]*:rolling-selection="!!p.rollingSelection"[^>]*@play="\(i,id\)=>p.playQueueItem\(i,id\)"[^>]*@move="\(i,d,id\)=>p.move\(i,d,id\)"[^>]*@remove="\(i,id\)=>p.remove\(i,id\)"/)
 assert.match(queue,/import \{[^}]*ChevronUp,ChevronDown\}/);assert.match(queue,/:disabled="position===0" @click="emit\('move',i,-1,song.id\)"/);assert.match(queue,/:disabled="position===queueLength-1" @click="emit\('move',i,1,song.id\)"/)
 assert.match(view,/<TrackCreditsPanel[^>]*:composer-link="composerLink"/);assert.match(credits,/role==='Composer'&&composerLink\(value\)/)
 assert.match(view,/<TrackInfoPanel[^>]*@play="playInspected" @select="infoAction"/);assert.match(info,/@select="emit\('select',\$event\)"/)
 assert.match(view,/<SignalPathPanel[^>]*@refresh-output="refreshSignal"/);assert.match(signal,/@click="emit\('refresh-output'\)"/)
 assert.equal((view.match(/<SyncedLyricLines ref="scroller"/g)||[]).length,2)
 for(const panel of [queue,credits,info,signal])assert.doesNotMatch(panel,/usePlayer\(|useLibrary\(|new Audio\(|\bwatch\(|\bapi\(/)
})

test('new library scan is scoped to saved new IDs and can retry a rejected scan',async()=>{
 const source=factory(await read('features/settings/settings-page.js'));let mount,fail=true
 let current={libraries:[{path:'/music',name:'Music',enabled:true}],lyrics:{},artwork:{},streaming:{},artist_rules:{}}
 const events=[],l={saveLibraries: libraries=>api('/settings','PATCH',{libraries}),refresh:async()=>{events.push('refresh');throw Error('refresh failed')},start:async(force,scope)=>{events.push(scope);if(fail)throw Error('scan failed')},notify:()=>{},fail:e=>events.push(e.message),stats:{libraries:[]},scan:{running:false}},player={}
 const api=async(path,method,data)=>{if(!method)return structuredClone(current);const added=data.libraries.filter(r=>r.enabled&&!current.libraries.some(old=>old.path===r.path));current.libraries=data.libraries;return {...structuredClone(current),new_library_ids:added.map(r=>r.name)}}
 const vm=make(source,{ref,computed,onMounted:fn=>mount=fn,api,l,player},'useSettingsPage({l,player,online:true})');await mount()
 vm.cfg.value.libraries.push({path:'/new',name:'new',enabled:true});assert.equal(vm.canScanNew.value,true)
 await vm.save('libraries',true);assert.deepEqual(events,[{library_ids:['new']},'scan failed','refresh','refresh failed']);assert.equal(vm.canScanNew.value,true)
 fail=false;await vm.save('libraries',true);assert.deepEqual(events.at(-1),{library_ids:['new']});assert.equal(vm.canScanNew.value,false)
 vm.cfg.value.libraries.push({path:'/later',name:'later',enabled:true});await vm.save('libraries');assert.equal(vm.canScanNew.value,false)
})

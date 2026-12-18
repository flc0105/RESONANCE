import {HOME_LAYOUT_KEY,HOME_STATS,HOME_SHELVES,HOME_ACTIVITY,HOME_RANKS,HOME_CHARTS,HOME_DISTRIBUTIONS,visibleRanks,visibleHomeRegions,homeDataNeeds,normalizeHomeLayout,readHomeLayout} from '../../../frontend/src/features/home/home-layout.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {featureScript,readFeatureSource} from '../fixtures/feature-page-fixture.mjs'
import * as http from '../../../frontend/src/core/http/api.js'
import {time,quality,albumDuration} from '../../../frontend/src/shared/format/media.js'
import {fetchLibraryPages,createLibraryPositions} from '../../../frontend/src/features/library/library-position.js'
import {trackSortOptions,favoriteSortOption} from '../../../frontend/src/features/library/track-sort.js'
import {initialListFilters,canSaveListFilters,saveListFilters} from '../../../frontend/src/app/session/session-state.js'

const read=file=>readFile(new URL('../../../frontend/src/'+file,import.meta.url),'utf8')
const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
const make=(source,deps,expression)=>new Function(...Object.keys(deps),source+'\nreturn '+expression)(...Object.values(deps))
const factory=source=>source.replace(/^import .*\n/gm,'').replace(/^export function /gm,'function ')

test('shared display formatting is independent of HTTP while preserving media labels',()=>{
 assert.deepEqual(Object.keys(http).sort(),['api','query'])
 assert.equal(time(7545),'125:45');assert.equal(time(-1),'0:00')
 assert.equal(albumDuration(7545),'2小时5分钟');assert.equal(albumDuration(59),'59秒')
 assert.equal(quality({codec:'FLAC',bits:24,rate:96000}),'FLAC 24/96');assert.equal(quality(null),'—')
})

test('library page rejects obsolete requests on navigation and after disposal',async()=>{
 const text=await readFeatureSource('features/library/LibraryView.vue'),pending=[];let dispose
 const route={path:'/tracks',fullPath:'/tracks',params:{},query:{}}
 const l={albumFavorites:[],fail:e=>{throw e}}
 const vm=make(featureScript(text),{ref,computed,watch:()=>{},nextTick:async()=>{},onBeforeUnmount:fn=>dispose=fn,onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useRouter:()=>({}),usePlayer:()=>({}),useLibrary:()=>l,useExtensions:()=>null,getWorkspace:()=>({}),browserStorage:()=>null,initialListFilters,canSaveListFilters,saveListFilters,libraryPositions:createLibraryPositions(),fetchLibraryPages,query:http.query,trackSortOptions,favoriteSortOption,api:path=>new Promise(resolve=>pending.push({path,resolve}))},'{load,items,total,busy}')
 const old=vm.load();route.query={q:'new'};route.fullPath='/tracks?q=new';const next=vm.load()
 pending[1].resolve({items:[{id:'new'}],total:1});await next
 pending[0].resolve({items:[{id:'old'}],total:1});await old;assert.deepEqual(vm.items.value,[{id:'new'}]);assert.equal(vm.busy.value,false)
 const late=vm.load();dispose();pending[2].resolve({items:[{id:'late'}],total:1});await late;assert.deepEqual(vm.items.value,[])
})

test('folder page preserves shared selection, layout persistence, and request/listener cleanup order',async()=>{
 const text=await readFeatureSource('features/folders/FoldersView.vue'),events=[],listeners=new Map(),provided=new Map(),storage=new Map([['resonance.folderWidth','300']]);let mounted,unmounted
 const window={addEventListener:(type,fn,capture)=>listeners.set(type,[fn,capture]),removeEventListener:(type,fn,capture)=>{assert.deepEqual(listeners.get(type),[fn,capture]);listeners.delete(type);events.push(type)}}
 const root={id:'r',name:'R',online:true},route={path:'/folders',query:{library_id:'r'}}
 const vm=make(featureScript(text),{ref,computed,watch:()=>{},onMounted:fn=>mounted=fn,onUnmounted:fn=>unmounted=fn,nextTick:async()=>{},provide:(key,value)=>provided.set(key,value),useRoute:()=>route,useRouter:()=>({}),useLibrary:()=>({stats:{libraries:[root]},scan:{running:false}}),usePlayer:()=>({}),useExtensions:()=>null,getWorkspace:()=>({}),createFolderLoader:()=>({}),createFolderSearch:()=>({cancel:()=>events.push('cancel')}),folderSearchScope:()=> 'all',localStorage:{getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value)},matchMedia:()=>({matches:false}),listenForMenuDismiss:()=>()=>events.push('dismiss'),window},'{menu,layout,treeWidth,showTree,toggleTree,keyResize,startResize,moveResize,stopResize}')
 assert.equal(provided.get('folderContext'),vm.menu);assert.ok(provided.has('folderLoader'));assert.ok(provided.has('folderRetry'))
 mounted();assert.equal(listeners.size,2);assert.equal(vm.treeWidth.value,300)
 vm.layout.value={clientWidth:800,querySelector:()=>({getBoundingClientRect:()=>({width:300})})};let prevented=0,captured
 vm.keyResize({key:'ArrowRight',preventDefault:()=>prevented++});assert.equal(prevented,1);assert.equal(storage.get('resonance.folderWidth'),'316')
 vm.startResize({button:0,clientX:100,pointerId:3,currentTarget:{setPointerCapture:id=>captured=id}});assert.equal(captured,3)
 vm.moveResize({clientX:200});vm.stopResize();assert.equal(storage.get('resonance.folderWidth'),'400')
 vm.menu.value={library_id:'r',path:'one'};vm.toggleTree();assert.equal(vm.menu.value,null);assert.equal(vm.showTree.value,false);assert.equal(storage.get('resonance.folderTreeVisible'),'false')
 unmounted();assert.deepEqual(events,['cancel','dismiss','resize','scroll']);assert.equal(listeners.size,0)
})

test('artist aliases retain page ownership and cannot apply a stale response to the new identity',async()=>{
 const source=await read('features/library/artist-aliases.js'),route={params:{id:'1'}},artist=ref({id:1,name:'First',aliases:['A']}),routes=[],notices=[];let reset,resolve,refreshes=0
 const router={replace:value=>routes.push(value)},l={scan:{running:false},refresh:async()=>refreshes++,notify:value=>notices.push(value),fail:e=>{throw e}}
 const vm=make(factory(source),{ref,watch:(getter,callback)=>reset=callback,api:()=>new Promise(done=>resolve=done),route,router,l,artist,listLink:ref({path:'/artists'}),isDisposed:()=>false},'useArtistAliases({route,router,l,artist,listLink,isDisposed})')
 vm.artistAction('aliases');assert.deepEqual(vm.aliasDraft.value,['A']);const pending=vm.saveAliases();route.params.id='2';artist.value={id:2,name:'Second',aliases:['B']};reset()
 resolve({aliases:['Merged'],active:false});await pending
 assert.deepEqual(artist.value.aliases,['B']);assert.equal(vm.aliasOpen.value,false);assert.deepEqual(routes,[]);assert.equal(refreshes,1);assert.equal(vm.aliasBusy.value,false)
})

test('home view disposal aborts the current request and disconnects its carousel observer',async()=>{
 const text=await readFeatureSource('features/home/HomeView.vue'),watches=[],requests=[],observed=[];let dispose,disconnected=0
 class ResizeObserver{constructor(callback){this.callback=callback}observe(node){observed.push(node)}disconnect(){disconnected++}}
 const vm=make(featureScript(text),{ListeningCalendar:{},SourceDistribution:{},GenreRank:{},HOME_LAYOUT_KEY,HOME_STATS,HOME_SHELVES,HOME_ACTIVITY,HOME_RANKS,HOME_CHARTS,HOME_DISTRIBUTIONS,visibleRanks,visibleHomeRegions,homeDataNeeds,normalizeHomeLayout,readHomeLayout,browserStorage:()=>null,onMounted:()=>{},ref,computed,watch:(...args)=>watches.push(args),nextTick:async()=>{},onBeforeUnmount:fn=>dispose=fn,useRoute:()=>({query:{}}),useLibrary:()=>({favorites:[],stats:{}}),usePlayer:()=>({}),api:(path,method,body,signal)=>new Promise(resolve=>requests.push({signal,resolve})),query:http.query,ResizeObserver},'{carousel,load,data}')
 const element={scrollLeft:0,clientWidth:100,scrollWidth:200};vm.carousel.value=element;watches.find(([source])=>source===vm.carousel)[1](element);assert.deepEqual(observed,[element])
 const pending=vm.load();dispose();assert.equal(requests[0].signal.aborted,true);assert.equal(disconnected,1);requests[0].resolve({summary:{seconds:42}});await pending;assert.deepEqual(vm.data.value,{})
})

test('extracted row and alias dialog use explicit props and events; mutation remains owned by the parent',async()=>{
 const row=await read('features/folders/components/FolderFileRow.vue'),folder=await read('features/folders/FoldersView.vue'),dialog=await read('features/library/components/ArtistAliasDialog.vue'),artist=await read('features/library/ArtistDetailView.vue')
 assert.match(folder,/<FolderFileRow v-for="f in group.rows"[^>]*:f="f"[^>]*@open="click\(f,group.library_id\)" @menu="rowMenu\(\$event,f,group.library_id\)"/)
 assert.match(row,/data-context-hold @contextmenu.prevent="emit\('menu',\$event\)"/);assert.match(row,/@click="emit\('open'\)"/);assert.match(row,/:disabled="!f.directory&&!f.track"/)
 assert.match(artist,/<ArtistAliasDialog v-if="artist" :artist="artist" :state="aliasState" :scanning="!!l.scan\?\.running"/)
 assert.match(dialog,/const \{[^}]*aliasOpen[^}]*saveAliases[^}]*\}=props.state/);assert.match(dialog,/<UiDialog v-model="aliasOpen"/);assert.match(dialog,/v-model:choices="aliasChoices"/);assert.match(dialog,/:disabled="aliasBusy\|\|scanning" @click="saveAliases"/)
 assert.doesNotMatch(row,/usePlayer|useLibrary|from .*extensions/);assert.doesNotMatch(dialog,/useLibrary|from .*core\/http/)
})

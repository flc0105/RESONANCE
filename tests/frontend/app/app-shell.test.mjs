import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {createSearchCache,searchCacheKey,searchKeyword} from '../../../frontend/src/features/search/global-search.js'
import {MIN_PANEL_HEIGHT,readPanelSize,savePanelSize} from '../../../frontend/src/app/session/session-state.js'

const source=path=>readFileSync(new URL('../../../frontend/src/app/'+path,import.meta.url),'utf8')
const moduleCode=path=>source(path).replace(/^import .*\n/gm,'').replace(/^export /gm,'')
const ref=value=>({value})
const computed=fn=>({get value(){return fn()}})

// Execute the extracted composable with the same dependency style used by the existing view tests.
function searchFixture(offline=false){
 const mounted=[],unmounted=[],watchers=[],listeners=new Map(),provided=new Map(),calls=[]
 const r={path:'/home',query:{}},router={push:value=>calls.push(value)}
 const document={addEventListener:(name,fn,capture)=>listeners.set(name,{fn,capture}),removeEventListener:(name,fn,capture)=>{assert.deepEqual(listeners.get(name),{fn,capture});listeners.delete(name)}}
 const watch=(src,fn,options)=>{const get=()=>Array.isArray(src)?src.map(x=>x.value):src();const entry={get,fn,last:get(),options};watchers.push(entry);if(options?.immediate)fn(entry.last)}
 const sync=()=>{for(const w of watchers){const value=w.get();if(JSON.stringify(value)!==JSON.stringify(w.last)){const previous=w.last;w.last=value;w.fn(value,previous)}}}
 const deps={ref,watch,nextTick:fn=>fn(),provide:(key,value)=>provided.set(key,value),onMounted:fn=>mounted.push(fn),onUnmounted:fn=>unmounted.push(fn),document,createSearchCache,searchCacheKey,searchKeyword}
 const make=new Function(...Object.keys(deps),moduleCode('shell/search-state.js')+'\nreturn useShellSearch')(...Object.values(deps))
 const controls=make({offline,r,router}),session={auth:ref(false),mustChange:ref(false)}
 controls.bindSession(session);controls.bindRoute();mounted.forEach(fn=>fn())
 return {controls,session,r,calls,sync,listeners,provided,unmount:()=>unmounted.forEach(fn=>fn())}
}

test('shell search retains one cache across header mounts, focuses the input, clears on auth change and disposes the pointer listener',()=>{
 const f=searchFixture(),s=f.controls,cache=f.provided.get(searchCacheKey)
 assert.ok(cache);assert.equal(f.listeners.size,1);assert.equal(f.listeners.get('pointerdown').capture,true)
 let focused=0,prevented=0;s.searchInput.value={focus:()=>focused++};s.searchArea.value={contains:target=>target==='inside'}
 s.key({metaKey:true,key:'k',preventDefault:()=>prevented++});assert.equal(prevented,1);assert.equal(focused,1);assert.equal(s.searchOpen.value,true)
 f.listeners.get('pointerdown').fn({target:'inside'});assert.equal(s.searchOpen.value,true)
 f.listeners.get('pointerdown').fn({target:'outside'});assert.equal(s.searchOpen.value,false)
 s.search.value=' Aimer ';s.find();assert.deepEqual(f.calls,[{path:'/search',query:{q:'Aimer'}}])
 f.r.path='/search';f.r.query={q:'Voyage'};f.sync();assert.equal(s.search.value,'Voyage');assert.equal(s.searchOpen.value,true)
 s.key({key:'Escape'});assert.equal(s.searchOpen.value,false)
 // Simulate the header disappearing on logout and returning after authorization.
 let cleared=0;const clear=cache.clear;cache.clear=()=>{cleared++;clear()}
 f.session.auth.value=true;f.sync();s.searchArea.value=null;s.searchInput.value=null
 f.session.mustChange.value=true;f.sync();assert.equal(cleared,1);assert.equal(s.search.value,'');assert.equal(s.searchOpen.value,false)
 f.session.mustChange.value=false;f.sync();assert.equal(s.search.value,'Voyage');assert.equal(s.searchOpen.value,true);assert.equal(f.provided.get(searchCacheKey),cache)
 f.unmount();assert.equal(f.listeners.size,0)
})

test('offline shell blocks global search without creating any navigation',()=>{
 const f=searchFixture(true),s=f.controls;s.search.value='test';s.showSearch();s.find();assert.equal(s.searchOpen.value,false);assert.deepEqual(f.calls,[]);f.unmount()
})

test('sidebar geometry and selected mode belong to one App lifecycle, not a conditional DOM node',()=>{
 const mount=[],unmount=[],listeners=new Map()
 const media={matches:true,addEventListener:(name,fn)=>listeners.set(name,fn),removeEventListener:(name,fn)=>{assert.equal(listeners.get(name),fn);listeners.delete(name)}}
 const deps={ref,computed,MIN_PANEL_HEIGHT,readPanelSize,savePanelSize,matchMedia:q=>{assert.equal(q,'(min-width:981px)');return media},onMounted:fn=>mount.push(fn),onUnmounted:fn=>unmount.push(fn)}
 const make=new Function(...Object.keys(deps),moduleCode('shell/sidebar-state.js')+'\nreturn useSidebarPane')(...Object.values(deps))
 const pane=make();mount.forEach(fn=>fn());assert.equal(pane.rightbarDesktop.value,true);assert.equal(pane.sidebarView.value,'queue')
 pane.paneHeight.value=96;pane.sidebarView.value='lyrics';pane.rightPane.value={};listeners.get('change')({matches:false});pane.rightPane.value=null
 assert.equal(pane.rightbarDesktop.value,false);assert.equal(pane.paneHeight.value,96);assert.equal(pane.sidebarView.value,'lyrics')
 listeners.get('change')({matches:true});assert.equal(pane.rightbarDesktop.value,true);unmount.forEach(fn=>fn());assert.equal(listeners.size,0)
})

test('App alone initializes session and shared providers; shell components bind to the supplied state',()=>{
 const app=source('App.vue'),header=source('shell/ShellHeader.vue'),login=source('shell/LoginShell.vue'),sidebar=source('shell/PlaybackSidebar.vue')
 assert.match(app,/p\.init\(\)/);assert.match(app,/workspace\.useSession\(\{p,l,storage,onKey:searchControls.key\}\)/)
 assert.match(app,/provide\(lyricSessionKey,lyricSession\)/);assert.match(app,/provide\(artistCreditLookupKey,artistCreditLookup\)/)
 assert.match(app,/<LoginShell v-if="!ready\|\|!auth\|\|mustChange" :session="session"\/>/)
 assert.match(app,/<ShellHeader[^>]*:search-controls="searchControls" :navigation-history="navigationHistory" @toggle-right="toggleRight"\/>/)
 assert.match(app,/<PlaybackSidebar v-if="!wide&&rightVisible&&rightbarDesktop" :p="p" :pane="pane" :lyrics="lyrics"\/>/)
 assert.match(login,/\}=props.session/);assert.match(login,/v-model="username"/);assert.match(login,/v-model="newPassword"/)
 assert.match(header,/\}=props.searchControls/);assert.match(header,/<UiSearchField v-if="searchOpen" ref="searchInput" v-model="search"/)
 assert.match(sidebar,/\}=props.pane/);assert.match(sidebar,/\}=props.lyrics/);assert.match(sidebar,/ref="rightPane"/)
 assert.match(sidebar,/<TrackCollectionActions v-if="p.current\?\.id" :track="p.current" compact only="favorite"/)
 assert.match(sidebar,/@dblclick="resetPaneHeight"/)
 for(const view of [header,login,sidebar])assert.doesNotMatch(view,/useAppSession\(|createLyricSession\(|useShellSearch\(|useSidebarPane\(|useSidebarLyrics\(|p\.init\(/)
})

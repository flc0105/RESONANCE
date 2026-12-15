import {readFeatureSource,featureScript} from '../fixtures/feature-page-fixture.mjs'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {fetchLibraryPages} from '../../../frontend/src/features/library/library-position.js'
const file=await readFeatureSource('features/home/HomeView.vue')
const setup=featureScript(file)
function fixture(){
  const requests=[],played=[],watches=[],route={query:{}},ref=value=>({value}),computed=fn=>({get value(){return fn()}})
  const l={favorites:['one'],stats:{artists:2,albums:3,tracks:4}},p={current:null,playing:false,playTrack(items){if(this.current?.id===items[0]?.id)played.push('pause');else played.push(items)},toggle:()=>played.push('pause')}
  const api=(path,method,data,signal)=>new Promise(resolve=>requests.push({path,signal,resolve}))
  const args={fetchLibraryPages,computed,ref,watch:(...args)=>watches.push(args),nextTick:fn=>Promise.resolve().then(fn),onBeforeUnmount:()=>{},useRoute:()=>route,useLibrary:()=>l,usePlayer:()=>p,api,query:o=>new URLSearchParams(o).toString(),quality:()=>'',Heart:'Heart',Users:'Users',Disc3:'Disc3',Music:'Music'}
  const vm=new Function(...Object.keys(args),setup+'\nreturn {stats,load,section,period,activity,items,summary,chooseActivity,more,play,data,error,busy,ratio,duration,rankTarget,activityTime,carousel,recentItems,canPrev,canNext}')(...Object.values(args))
  return {vm,requests,route,played,p,watches}
}
test('home loads real sections, paginates and ignores late responses',async()=>{
  const {vm,requests,route}=fixture()
  assert.deepEqual(vm.stats.value.map(s=>[s.path,s.value]),[['/favorites',1],['/artists',2],['/albums',3],['/tracks',4]])
  const first=vm.load();vm.period.value='7';const second=vm.load();assert.equal(requests[0].signal.aborted,true);assert.match(requests[1].path,/period=7/)
  requests[1].resolve({summary:{seconds:60,plays:1},added:{items:[{id:'a'}]}});await second
  requests[0].resolve({summary:{seconds:1000}});await first;assert.equal(vm.summary.value.seconds,60)
  route.query.section='added';const page=vm.load({reset:true});requests[2].resolve({added:{items:[{id:'a'}],more:true}});await page
  const next=vm.load({append:true});assert.match(requests[3].path,/offset=1/);requests[3].resolve({added:{items:[{id:'b'}],more:false}});await next;assert.deepEqual(vm.items('added').map(x=>x.id),['a','b'])
  route.query.section=['added'];assert.equal(vm.section.value,'')
})
test('home links use existing routes and playback uses the shared player',()=>{
  const {vm,p,played}=fixture();const t={id:'a',title:'Music'};vm.play(t);assert.deepEqual(played,[[t]]);p.current=t;p.playing=true;vm.play(t);assert.equal(played[1],'pause');assert.equal(vm.rankTarget('albums',t),'/albums/a');assert.deepEqual(vm.more('tracks'),{path:'/home',query:{section:'tracks'}})
  assert.equal(vm.duration(3661),'1h 1m 1s');assert.equal(vm.duration(179),'2m 59s');assert.equal(vm.duration(0),'0s');assert.equal(vm.duration(30),'30s')
})

test('pending listening intervals survive in-flight responses and reload',async()=>{
  const {ListeningSession}=await import('../../../frontend/src/features/playback/listening.js')
  const {webcrypto}=await import('node:crypto');if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:webcrypto})
  const source=(await readFile(new URL('../../../frontend/src/features/playback/playback-source.js',import.meta.url),'utf8')).replace(/^import .*\n/gm,'').replace(/^export /gm,'')
  const calls=[],requests=[],data=new Map()
  const storage={get length(){return data.size},key:i=>[...data.keys()][i],getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)}
  const useLibrary=()=>({recordPlay:e=>new Promise(resolve=>calls.push({e,resolve}))})
  const api=(...args)=>{requests.push(args);return new Promise(()=>{})}
  const factory=new Function('ListeningSession','useLibrary','api',source+'\nreturn listeningTracker')(ListeningSession,useLibrary,api)
  const tracker=factory(storage),track={id:'one',duration:180};tracker.select(track);tracker.start(track,{position:0,now:0,rate:1})
  const at=seconds=>tracker.sample({position:seconds,now:seconds*1000,rate:1})
  at(15);at(30);assert.equal(calls.length,1);assert.equal(data.size,2)
  calls[0].resolve();await new Promise(r=>setTimeout(r,0));assert.equal(calls.length,2);assert.equal(data.size,1)
  const saved=tracker.snapshot();at(34);tracker.stop();assert.equal(data.size,2);tracker.dispose()
  const restored=factory(storage);restored.select(track,saved.id,saved);assert.deepEqual(restored.snapshot(),saved)
  restored.activate();assert.equal(calls.length,3);assert.equal(calls[2].e.session_id,saved.id)
  calls[2].resolve();await new Promise(r=>setTimeout(r,0));assert.equal(calls.length,4);assert.equal(calls[3].e.segments[0].seconds,4);calls[3].resolve();await new Promise(r=>setTimeout(r,0));assert.equal(data.size,0)
  calls[1].resolve();await new Promise(r=>setTimeout(r,0));assert.ok(requests.some(a=>a[4].keepalive===true))
})


test('recent album artwork and title open the album rather than playing it',()=>{
  const {vm,played,requests}=fixture()
  assert.equal(vm.rankTarget('albums',{id:'release'}),'/albums/release')
  assert.match(file,/<RouterLink class="artwrap"[^>]*:to="rankTarget\('albums',t\)"/)
  assert.match(file,/class="card-title"[^>]*:to="rankTarget\('albums',t\)"/)
  assert.doesNotMatch(file,/playAlbum|playingAlbum|cover-play/)
  assert.deepEqual(played,[]);assert.deepEqual(requests,[])
})


test('recent activity preserves relative labels and formats older dates as yyyy/mm/dd',()=>{
  const {vm,route}=fixture()
  const today=new Date(),localDay=offset=>new Date(today.getFullYear(),today.getMonth(),today.getDate()+offset,12)
  const stamp=new Date(today.getFullYear()-1,0,2,12),expected=`${stamp.getFullYear()}/01/02`
  const added_at=d=>d.getTime()
  const played_at=d=>d.toISOString().slice(0,19).replace('T',' ')
  for(const [offset,label] of [[0,'今天'],[-1,'昨天'],[-2,'2 天前'],[-6,'6 天前']]){
    vm.activity.value='added';assert.equal(vm.activityTime({added_at:added_at(localDay(offset))}),label+'添加')
    vm.activity.value='played';assert.equal(vm.activityTime({played_at:played_at(localDay(offset))}),label+'播放')
  }
  vm.activity.value='added';assert.equal(vm.activityTime({added_at:added_at(stamp)}),expected)
  assert.equal(vm.activityTime({added_at:null}),'');assert.equal(vm.activityTime({added_at:'invalid'}),'')
  vm.activity.value='played';assert.equal(vm.activityTime({played_at:played_at(stamp)}),expected)
  assert.equal(vm.activityTime({played_at:'invalid'}),'')
  route.query.section='added';assert.equal(vm.activityTime({added_at:added_at(stamp)}),expected)
  assert.equal(vm.activityTime({added_at:added_at(localDay(0))}),'今天添加')
  route.query.section='played';vm.activity.value='added';assert.equal(vm.activityTime({played_at:played_at(stamp)}),expected)
  assert.equal(vm.activityTime({played_at:played_at(localDay(-1))}),'昨天播放')
})


test('recent album carousel returns to the first card after the leading album changes, not after timing-only refreshes',async()=>{
  const {vm,watches}=fixture()
  const calls=[],c={scrollLeft:200,clientWidth:1000,scrollWidth:2400,scrollTo(options){calls.push(options);this.scrollLeft=options.left}}
  vm.carousel.value=c
  const [,changed,options]=watches.find(([source])=>source===vm.recentItems)
  assert.equal(options.flush,'post')
  for(const key of ['added','played']){
    vm.activity.value=key;c.scrollLeft=200;calls.length=0
    changed([{id:'new'},{id:'old'}],[{id:'old'}])
    assert.deepEqual(calls,[{left:0,behavior:'instant'}]);assert.equal(vm.canPrev.value,false);assert.equal(vm.canNext.value,true)
    c.scrollLeft=400;calls.length=0
    changed([{id:'new',played_at:'updated'},{id:'old'}],[{id:'new',played_at:'before'},{id:'old'}])
    assert.equal(c.scrollLeft,400);assert.equal(calls.length,0);assert.equal(vm.canPrev.value,true)
  }
  vm.chooseActivity('added');await Promise.resolve()
  assert.equal(vm.activity.value,'added');assert.equal(c.scrollLeft,0)
  vm.carousel.value=null
  const [,elementChanged]=watches.find(([source])=>source===vm.carousel)
  elementChanged(null);assert.equal(vm.canPrev.value,false);assert.equal(vm.canNext.value,false)
})

test('expanded activity results are not horizontally reset when paginated or refreshed',()=>{
  const {vm,watches,route}=fixture();route.query.section='played'
  let resets=0;vm.carousel.value={scrollLeft:0,clientWidth:800,scrollWidth:800,scrollTo(){resets++}}
  const [,changed]=watches.find(([source])=>source===vm.recentItems)
  changed([{id:'a'},{id:'b'}],[{id:'a'}]);changed([{id:'new'},{id:'a'}],[{id:'a'}])
  assert.equal(resets,0)
})

test('Home keeps its own Now Playing toggle while extensions share the library preference',async()=>{
 const {readPanel,savePanel,readHomePanel,saveHomePanel}=await import('../../../frontend/src/app/session/session-state.js')
 const app=await readFile(new URL('../../../frontend/src/app/App.vue',import.meta.url),'utf8'),css=await readFile(new URL('../../../frontend/src/shared/styles/runtime.css',import.meta.url),'utf8')
 const header=await readFile(new URL('../../../frontend/src/app/shell/ShellHeader.vue',import.meta.url),'utf8')
 const prefs=app.slice(app.indexOf('const storage=browserStorage()'),app.indexOf('const pane=useSidebarPane()')),wide=app.slice(app.indexOf('const playbackView=computed'),app.indexOf('const searchControls=useShellSearch'))
 const map=new Map(),storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v)},r={path:'/home',query:{}},ref=value=>({value}),computed=fn=>({get value(){return fn()}})
 const init=()=>new Function('browserStorage','readPanel','savePanel','readHomePanel','saveHomePanel','ref','computed','r','extensions',prefs+wide+'\nreturn {wide,rightVisible,toggleRight,isHome,canToggleRight}')(()=>storage,readPanel,savePanel,readHomePanel,saveHomePanel,ref,computed,r,{pages:()=>[]})
 const view=init();assert.equal(view.wide.value,true);assert.equal(view.rightVisible.value,false);view.toggleRight();assert.equal(view.wide.value,false);assert.equal(view.rightVisible.value,true)
 r.path='/tracks';view.toggleRight();assert.equal(view.rightVisible.value,false);r.path='/home';assert.equal(init().rightVisible.value,true);assert.equal(view.wide.value,false)
 r.query.section='artists';assert.equal(view.wide.value,true);assert.equal(view.canToggleRight.value,false);r.query={};r.path='/lyrics';assert.equal(view.wide.value,true);assert.equal(view.canToggleRight.value,false);r.path='/home';view.toggleRight();assert.equal(init().rightVisible.value,false)
 // Both generic and explicitly registered extension routes share the library preference.
 for(const route of [{path:'/extensions/audio_visualizer/spectrum',name:'extension-page',meta:{}},{path:'/flac-manager',name:'extension-page:flac_manager:manager',meta:{extensionPage:true}},{path:'/extensions/qobuz_downloader/download',name:'extension-page',meta:{}}]){
  Object.assign(r,route);assert.equal(view.rightVisible.value,false);assert.equal(view.wide.value,true);assert.equal(view.canToggleRight.value,true)
  view.toggleRight();assert.equal(view.wide.value,false);assert.equal(view.canToggleRight.value,true);assert.equal(init().rightVisible.value,true)
  Object.assign(r,{path:'/tracks',name:undefined,meta:{}});assert.equal(view.rightVisible.value,true);assert.equal(view.wide.value,false)
  Object.assign(r,route);view.toggleRight();assert.equal(view.wide.value,true);assert.equal(view.canToggleRight.value,true);assert.equal(init().rightVisible.value,false)
 }
 Object.assign(r,{path:'/home',name:undefined,meta:{}});assert.equal(view.rightVisible.value,false);assert.equal(view.canToggleRight.value,true)
 for(const path of ['/settings','/genres','/now-playing','/signal','/info','/credits']){r.path=path;assert.equal(view.wide.value,true);assert.equal(view.canToggleRight.value,false)}
 assert.match(app,/:can-toggle-right="canToggleRight"/);assert.match(app,/<PlaybackSidebar v-if="!wide&&rightVisible&&rightbarDesktop"/)
 assert.match(header,/v-if="canToggleRight" class="rightbar-toggle"/);assert.match(css,/@media\(min-width:981px\)\{[\s\S]*?\.live-app\.rightbar-hidden/);assert.match(css,/@media\(max-width:980px\)\{\.live-app \.main\{grid-column:2\/4\}\}/);assert.doesNotMatch(css,/@media\(max-width:1100px\)\{\.live-app \.main/)
})
test('persisted qualifying batch precedes its tail even if storage enumerates them backwards',async()=>{
 const {ListeningSession}=await import('../../../frontend/src/features/playback/listening.js')
 const source=(await readFile(new URL('../../../frontend/src/features/playback/playback-source.js',import.meta.url),'utf8')).replace(/^import .*\n/gm,'').replace(/^export /gm,'')
 const initial={track_id:'a',session_id:'one',initial:true,segments:[{id:'first',start:1,end:16,seconds:15}]},tail={track_id:'a',session_id:'one',segments:[{id:'last',start:16,end:20,seconds:4}]}
 const values=new Map([['resonance.listening.pending.last',JSON.stringify(tail)],['resonance.listening.pending.first',JSON.stringify(initial)]])
 const storage={get length(){return values.size},key:i=>[...values.keys()][i],getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v),removeItem:k=>values.delete(k)}
 const calls=[],apiCalls=[],useLibrary=()=>({recordPlay:e=>new Promise(resolve=>calls.push({e,resolve}))}),api=(...args)=>{apiCalls.push(args);return new Promise(()=>{})}
 const tracker=new Function('ListeningSession','useLibrary','api',source+'\nreturn listeningTracker')(ListeningSession,useLibrary,api)(storage)
 tracker.activate();assert.equal(calls[0].e.segments[0].id,'first');tracker.pagehide();assert.deepEqual(apiCalls.map(x=>x[2].segments[0].id),['first']);calls[0].resolve();await new Promise(r=>setTimeout(r,0));assert.equal(calls[1].e.segments[0].id,'last');calls[1].resolve();await new Promise(r=>setTimeout(r,0));assert.equal(values.size,0)
})

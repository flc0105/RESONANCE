import {readFeatureSource,featureScript} from '../fixtures/feature-page-fixture.mjs'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {HOME_LAYOUT_KEY,HOME_STATS,HOME_SHELVES,HOME_ACTIVITY,HOME_RANKS,HOME_CHARTS,HOME_DISTRIBUTIONS,visibleRanks,visibleHomeRegions,homeDataNeeds,normalizeHomeLayout,readHomeLayout} from '../../../frontend/src/features/home/home-layout.js'
import {byteSize} from '../../../frontend/src/shared/format/media.js'
import {fetchLibraryPages} from '../../../frontend/src/features/library/library-position.js'
const file=await readFeatureSource('features/home/HomeView.vue')
const setup=featureScript(file)
function fixture({distributions=false,at=Date.now()}={}){
  const requests=[],played=[],watches=[],cleanup=[],mounted=[],route={query:{}},ref=value=>({value}),computed=fn=>({get value(){return fn()}})
  let time=at,timerId=0;const timers=new Map()
  const clock=class extends Date{constructor(...args){super(...(args.length?args:[time]))}static now(){return time}}
  const setTimer=(fn,ms)=>{const id=++timerId;timers.set(id,{fn,at:time+ms});return id},clearTimer=id=>timers.delete(id)
  function advance(ms){time+=ms;for(const [id,t] of [...timers])if(t.at<=time){timers.delete(id);t.fn()}}
  const l={favorites:['one'],stats:{artists:2,albums:3,tracks:4}},p={current:null,playing:false,playTrack(items){if(this.current?.id===items[0]?.id)played.push('pause');else played.push(items)},toggle:()=>played.push('pause')}
  const api=(path,method,data,signal)=>new Promise((resolve,reject)=>requests.push({path,signal,resolve,reject}))
  const args={ListeningCalendar:{},SourceDistribution:{},GenreRank:{},HOME_LAYOUT_KEY,HOME_STATS,HOME_SHELVES,HOME_ACTIVITY,HOME_RANKS,HOME_CHARTS,HOME_DISTRIBUTIONS,visibleRanks,visibleHomeRegions,homeDataNeeds,normalizeHomeLayout,readHomeLayout:()=>normalizeHomeLayout(distributions?{}:{sources:false,audioSpecs:false,libraryGenres:false}),byteSize,browserStorage:()=>null,onMounted:fn=>mounted.push(fn),document:{hidden:false,addEventListener(){},removeEventListener(){}},Clock:'Clock',HardDrive:'HardDrive',LibraryBig:'LibraryBig',Music2:'Music2',fetchLibraryPages,computed,ref,watch:(...args)=>watches.push(args),nextTick:fn=>Promise.resolve().then(fn),onBeforeUnmount:fn=>cleanup.push(fn),window:{addEventListener(){},removeEventListener(){}},Date:clock,setTimeout:setTimer,clearTimeout:clearTimer,useRoute:()=>route,useLibrary:()=>l,usePlayer:()=>p,api,query:o=>new URLSearchParams(o).toString(),quality:()=>'',Heart:'Heart',Users:'Users',Disc3:'Disc3',Music:'Music'}
  const vm=new Function(...Object.keys(args),setup+'\nreturn {layout,renderRegions,charts,calendarSelection,calendarYearOptions,calendarKey,chooseCalendar,visibleShelves,selectedActivity,showRankings,stats,load,section,period,activity,items,summary,chooseActivity,more,play,data,error,busy,ratio,duration,rankTarget,activityTime,carousel,recentItems,canPrev,canNext}')(...Object.values(args))
  return {vm,requests,route,played,p,l,watches,advance,mount:()=>mounted.forEach(fn=>fn()),dispose:()=>cleanup.forEach(fn=>fn())}
}
const flush=()=>new Promise(resolve=>setImmediate(resolve))
async function settle(requests,start=0){for(let i=start;i<requests.length;i++){requests[i].resolve(resultFor(requests[i]));await flush()}return requests.length}
const params=request=>new URLSearchParams(request.path.split('?')[1])
const resultFor=request=>{
  const q=params(request),result={}
  for(const key of (q.get('shelves')||'').split(',').filter(Boolean))result[key]={items:[{id:key}],more:true}
  if(q.get('summary')==='1')result.summary={seconds:({7:7,30:30,all:90})[q.get('period')],plays:1}
  if(q.get('rankings')==='1')for(const key of (q.get('rank_keys')||'').split(',').filter(Boolean))result[key]={items:[{id:key+'-'+q.get('period'),seconds:1}]}
  if(q.get('calendar')==='1')result.calendar={days:[{date:q.get('calendar_range'),seconds:1}],years:[2026,2025,2024]}
  if(q.get('sources')==='1')result.sources=[]
  if(q.get('audioSpecs')==='1')result.audioSpecs=[]
  if(q.get('libraryGenres')==='1')result.libraryGenres={total:4,items:[{id:'rock',name:'Rock',count:2}]}
  if(q.get('composers')==='1')result.composers=12
  return result
}
test('home keeps preview and 24-item detail paging separate and ignores stale detail responses',async()=>{
  const {vm,requests,route,watches,dispose}=fixture()
  assert.deepEqual(vm.stats.value.map(s=>[s.path,s.value]),[['/favorites',1],['/artists',2],['/albums',3],['/tracks',4]])
  const initial=vm.load();assert.equal(params(requests[0]).get('shelves'),'added')
  requests[0].resolve(resultFor(requests[0]));await flush()
  await settle(requests,1);await initial
  const n=requests.length;route.query.section='added';watches.find(([source])=>source===vm.section)[1]('added')
  assert.equal(params(requests[n]).get('limit'),'24')
  const page=vm.load({reset:true});assert.equal(requests[n].signal.aborted,true)
  requests[n+1].resolve({added:{items:[{id:'a'}],more:true}});await page
  requests[n].resolve({added:{items:[{id:'stale'}]}});await flush();assert.equal(vm.items('added')[0].id,'a')
  const next=vm.load({append:true});assert.equal(params(requests[n+2]).get('offset'),'1');requests[n+2].resolve({added:{items:[{id:'b'}],more:false}});await next;assert.deepEqual(vm.items('added').map(x=>x.id),['a','b'])
  route.query={};watches.find(([source])=>source===vm.section)[1]('');assert.equal(vm.items('added')[0].id,'added');assert.equal(requests.length,n+3)
  route.query.section=['added'];assert.equal(vm.section.value,'');dispose()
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
 const prefs=app.slice(app.indexOf('const storage=browserStorage()'),app.indexOf('const pane=useSidebarPane(')),wide=app.slice(app.indexOf('const playbackView=computed'),app.indexOf('const searchControls=useShellSearch'))
 const map=new Map(),storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v)},r={path:'/home',query:{}},ref=value=>({value}),computed=fn=>({get value(){return fn()}})
 const init=()=>new Function('browserStorage','readPanel','savePanel','readHomePanel','saveHomePanel','ref','computed','r','extensions',prefs+wide+'\nreturn {wide,rightVisible,toggleRight,isHome,canToggleRight}')(()=>storage,readPanel,savePanel,readHomePanel,saveHomePanel,ref,computed,r,{pages:()=>[]})
 const view=init();assert.equal(view.wide.value,true);assert.equal(view.rightVisible.value,false);view.toggleRight();assert.equal(view.wide.value,false);assert.equal(view.rightVisible.value,true)
 r.path='/tracks';view.toggleRight();assert.equal(view.rightVisible.value,false);r.path='/home';assert.equal(init().rightVisible.value,true);assert.equal(view.wide.value,false)
 r.query.section='artists';assert.equal(view.wide.value,true);assert.equal(view.canToggleRight.value,false);r.query={};r.path='/lyrics';assert.equal(view.wide.value,true);assert.equal(view.canToggleRight.value,false);r.path='/home';view.toggleRight();assert.equal(init().rightVisible.value,false)
 r.path='/browse';assert.equal(view.wide.value,false);assert.equal(view.canToggleRight.value,true);assert.equal(view.rightVisible.value,false)
 view.toggleRight();r.query={field:'genre',value:'Rock'};assert.equal(init().rightVisible.value,true);assert.equal(view.wide.value,false)
 r.path='/tracks';r.query={};assert.equal(view.rightVisible.value,true);view.toggleRight()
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


test('six equal shelves: current first, remaining batch, selected period, charts, composers, then other periods',async()=>{
 const {vm,requests,dispose}=fixture();vm.layout.value=normalizeHomeLayout({audioSpecs:false,libraryGenres:false,shelves:HOME_ACTIVITY,stats:['composers','size','duration','libraries'],rankEnabled:[],calendar:true,sources:true})
 vm.chooseActivity('random');assert.equal(vm.showRankings.value,true);const initial=vm.load();assert.equal(params(requests[0]).get('shelves'),'random');vm.chooseActivity('anniversary');assert.equal(requests.length,1)
 await settle(requests);await initial
 assert.equal(params(requests[1]).get('shelves'),HOME_ACTIVITY.filter(x=>x!=='random').join(','));assert.equal(params(requests[2]).get('period'),'30');assert.equal(params(requests[2]).get('summary'),'1');assert.equal(params(requests[2]).get('rank_keys'),'');assert.equal(params(requests[3]).get('calendar'),'1');assert.equal(params(requests[4]).get('composers'),'1');assert.deepEqual(requests.slice(5).map(r=>params(r).get('period')),['7','all']);assert.equal(vm.stats.value[0].value,12)
 for(const key of HOME_ACTIVITY){vm.chooseActivity(key);assert.equal(vm.recentItems.value[0].id,key)}assert.equal(requests.length,7);dispose()
})
function changePeriod(vm,watches,value){vm.period.value=value;watches.find(([source])=>source===vm.period)[1]()}
function changeLayout(vm,watches,value){vm.layout.value=normalizeHomeLayout({...vm.layout.value,...value});watches.find(([source])=>source===vm.layout)[1]()}
function listening(watches){return watches.find(([source])=>typeof source==='function'&&String(source).includes('l.listeningRevision'))[1]}

test('rank periods prefetch once, switch without requests or clearing, and show only correct-period data',async()=>{
 const {vm,requests,watches,dispose}=fixture();const initial=vm.load();await settle(requests);await initial;assert.equal(requests.length,5)
 for(const range of ['7','30','all','7','all','30']){changePeriod(vm,watches,range);assert.equal(vm.items('artists')[0].id,'artists-'+range);assert.equal(vm.summary.value.seconds,({7:7,30:30,all:90})[range])}assert.equal(requests.length,5);dispose()
})
test('rapid period changes retain the in-flight response in its own cache, never restart it',async()=>{
 const {vm,requests,watches,dispose}=fixture();const initial=vm.load();requests[0].resolve(resultFor(requests[0]));await flush();requests[1].resolve(resultFor(requests[1]));await flush();assert.equal(params(requests[2]).get('period'),'30')
 changePeriod(vm,watches,'7');changePeriod(vm,watches,'all');assert.equal(requests[2].signal.aborted,false);requests[2].resolve(resultFor(requests[2]));await flush();assert.equal(vm.summary.value,undefined);assert.equal(params(requests[3]).get('period'),'all');changePeriod(vm,watches,'30');assert.equal(vm.summary.value.seconds,30);await settle(requests,3);await initial;assert.equal(requests.length,5);changePeriod(vm,watches,'7');assert.equal(vm.summary.value.seconds,7);assert.equal(requests.length,5);dispose()
})
test('only missing ranking fields query; hiding and ordering never refetch existing data; summary cannot be hidden',async()=>{
 const {vm,requests,watches,dispose}=fixture();const initial=vm.load();await settle(requests);await initial;const n=requests.length
 changeLayout(vm,watches,{...vm.layout.value,rankEnabled:['artists','genres']});assert.equal(vm.items('artists')[0].id,'artists-30');assert.deepEqual(vm.items('albums'),[]);assert.equal(params(requests[n]).get('rank_keys'),'genres');assert.equal(params(requests[n]).get('summary'),'0');await settle(requests,n);assert.equal(requests.length,n+3);assert.ok(requests.slice(n).every(r=>params(r).get('rank_keys')==='genres'&&params(r).get('summary')==='0'))
 changeLayout(vm,watches,{...vm.layout.value,rankOrder:['genres','artists'],shelfOrder:['played','added']});assert.deepEqual(vm.visibleShelves.value.map(s=>s.id),['played','added']);assert.equal(requests.length,n+3)
 changeLayout(vm,watches,{...vm.layout.value,rankEnabled:[],rankings:false});assert.equal(vm.showRankings.value,true);assert.equal(vm.summary.value.seconds,30);assert.equal(requests.length,n+3);dispose()
})
test('listening refresh is limited to selected rank period; stale cached data stays visible and refreshes on selection',async()=>{
 const {vm,requests,watches,advance,dispose}=fixture();vm.layout.value=normalizeHomeLayout({sources:false,audioSpecs:false,libraryGenres:false,shelves:['random'],calendar:true});const initial=vm.load();await settle(requests);await initial;const n=requests.length
 advance(15000);listening(watches)();assert.equal(requests.length,n);advance(45000);assert.equal(params(requests[n]).get('period'),'30');assert.equal(vm.summary.value.seconds,30);await settle(requests,n);assert.equal(requests.length,n+2);assert.equal(params(requests[n+1]).get('calendar'),'1');changePeriod(vm,watches,'7');assert.equal(vm.summary.value.seconds,7);assert.equal(params(requests[n+2]).get('period'),'7');await settle(requests,n+2);assert.equal(requests.length,n+3);dispose()
})
test('disabled shelves never query; hiding in-flight fields keeps valid response; visibility invalidates every range',async()=>{
 const {vm,requests,watches,dispose}=fixture();vm.layout.value=normalizeHomeLayout({sources:false,audioSpecs:false,libraryGenres:false,shelves:['random','favorites'],rankEnabled:[]});vm.chooseActivity('random');const initial=vm.load();requests[0].resolve(resultFor(requests[0]));await flush();assert.equal(params(requests[1]).get('shelves'),'favorites');changeLayout(vm,watches,{...vm.layout.value,shelves:['random']});assert.equal(requests[1].signal.aborted,false);await settle(requests,1);await initial;assert.deepEqual(vm.items('favorites'),[])
 const n=requests.length;const visibility=watches.find(([source])=>typeof source==='function'&&String(source).includes('l.enabledLibraryIds'))[1];visibility();assert.equal(vm.summary.value,undefined);assert.deepEqual(vm.items('random'),[]);assert.equal(params(requests[n]).get('shelves'),'random');await settle(requests,n);assert.equal(requests.length,n+4);dispose()
})
test('failed prefetch does not erase current data; selecting failed period retries only its fields',async()=>{
 const {vm,requests,watches,dispose}=fixture();const initial=vm.load();for(let i=0;i<3;i++){requests[i].resolve(resultFor(requests[i]));await flush()}requests[3].reject(new Error('offline'));await flush();await settle(requests,4);await initial;assert.equal(vm.summary.value.seconds,30);assert.equal(vm.error.value,'');changePeriod(vm,watches,'7');assert.equal(params(requests[5]).get('period'),'7');await settle(requests,5);assert.equal(vm.summary.value.seconds,7);dispose()
})
test('album detail routes remain accessible and titles remain shared',()=>{
 const {vm,route,watches,dispose}=fixture();vm.chooseActivity('played');assert.equal(vm.selectedActivity.value,'played');changeLayout(vm,watches,{shelves:['random']});assert.equal(vm.selectedActivity.value,'random');route.query.section='favorites';assert.equal(vm.showRankings.value,false);assert.equal(vm.more('favorites').query.section,'favorites');assert.match(file,/class="shelf-title">\{\{titles\[selectedActivity\]\}\}/);dispose()
})

test('played and rediscover keep their original independent 30/60-second refresh cadence',async()=>{
 const {vm,requests,watches,advance,dispose}=fixture();vm.layout.value=normalizeHomeLayout({sources:false,audioSpecs:false,libraryGenres:false,shelves:['played','rediscover'],rankEnabled:[]});const initial=vm.load();await settle(requests);await initial;const n=requests.length
 advance(15000);listening(watches)();assert.equal(requests.length,n);advance(15000);assert.equal(params(requests[n]).get('shelves'),'played');listening(watches)();await settle(requests,n);assert.equal(requests.length,n+1);advance(30000);assert.equal(params(requests[n+1]).get('shelves'),'rediscover,played');await settle(requests,n+1);assert.equal(params(requests[n+2]).get('period'),'30');assert.equal(requests.length,n+3);dispose()
})
test('library visibility rejects an old in-flight period before rebuilding all caches',async()=>{
 const {vm,requests,watches,dispose}=fixture();const initial=vm.load();for(let i=0;i<2;i++){requests[i].resolve(resultFor(requests[i]));await flush()}const old=requests[2];const visibility=watches.find(([source])=>typeof source==='function'&&String(source).includes('l.enabledLibraryIds'))[1];visibility();assert.equal(old.signal.aborted,true);old.resolve({summary:{seconds:999},artists:{items:[{id:'old'}]}});await flush();assert.equal(vm.summary.value,undefined);assert.deepEqual(vm.items('artists'),[]);await settle(requests,3);await initial;assert.equal(vm.summary.value.seconds,30);assert.equal(vm.items('artists')[0].id,'artists-30');dispose()
})


test('calendar rolling and natural years use independent caches, preserve in-flight results and only fetch once',async()=>{
 const {vm,requests,dispose}=fixture({distributions:true});vm.layout.value=normalizeHomeLayout({calendar:true});const initial=vm.load();await settle(requests);await initial;const n=requests.length
 assert.equal(vm.calendarSelection.value,'rolling');assert.equal(vm.data.value.calendar.days[0].date,'rolling');assert.deepEqual(vm.charts.value.map(c=>c.id),['sources','audioSpecs','libraryGenres'])
 vm.chooseCalendar('2025');assert.equal(params(requests[n]).get('calendar_range'),'2025');assert.equal(vm.data.value.calendar,undefined);vm.chooseCalendar('2024');vm.chooseCalendar('rolling');assert.equal(requests[n].signal.aborted,false);assert.equal(vm.data.value.calendar.days[0].date,'rolling');await settle(requests,n);assert.equal(requests.length,n+2)
 vm.chooseCalendar('2025');assert.equal(vm.data.value.calendar.days[0].date,'2025');vm.chooseCalendar('2024');assert.equal(vm.data.value.calendar.days[0].date,'2024');vm.chooseCalendar('rolling');assert.equal(requests.length,n+2);assert.ok(requests.slice(n).every(r=>params(r).get('libraryGenres')==='0'&&params(r).get('summary')==='0'));dispose()
})
test('library distribution ignores listening range, playback and reordering; enabling one only fetches that card',async()=>{
 const {vm,requests,watches,advance,dispose}=fixture({distributions:true});const initial=vm.load();await settle(requests);await initial;const n=requests.length
 changePeriod(vm,watches,'7');changeLayout(vm,watches,{distributionOrder:['libraryGenres','sources','audioSpecs']});assert.equal(requests.length,n);assert.equal(vm.charts.value[0].id,'libraryGenres');assert.equal(vm.data.value.libraryGenres.total,4)
 advance(60000);listening(watches)();await settle(requests,n);assert.ok(requests.slice(n).every(r=>['libraryGenres','sources','audioSpecs'].every(k=>params(r).get(k)==='0')))
 const m=requests.length;changeLayout(vm,watches,{libraryGenres:false});assert.equal(requests.length,m);changeLayout(vm,watches,{libraryGenres:true});assert.equal(params(requests[m]).get('libraryGenres'),'1');assert.equal(params(requests[m]).get('sources'),'0');await settle(requests,m);assert.equal(requests.length,m+1);dispose()
})
test('listening while viewing an old year leaves that year cached; rolling refreshes on return',async()=>{
 const {vm,requests,watches,advance,dispose}=fixture({at:new Date(2026,11,18,12).getTime()});vm.layout.value=normalizeHomeLayout({calendar:true,sources:false,audioSpecs:false,libraryGenres:false});const initial=vm.load();await settle(requests);await initial
 vm.chooseCalendar('2025');await settle(requests,requests.length-1);const n=requests.length;advance(60000);listening(watches)();await settle(requests,n);assert.ok(requests.slice(n).every(r=>params(r).get('calendar')==='0'));assert.equal(vm.data.value.calendar.days[0].date,'2025');const m=requests.length;vm.chooseCalendar('rolling');assert.equal(params(requests[m]).get('calendar_range'),'rolling');await settle(requests,m);assert.equal(requests.length,m+1);dispose()
})


test('midnight across New Year extends the year selector without changing the selected rolling range',async()=>{
 const {vm,requests,advance,mount,dispose}=fixture({at:new Date(2026,11,31,23,59,59).getTime()});vm.layout.value=normalizeHomeLayout({calendar:true,sources:false,audioSpecs:false,libraryGenres:false});mount();const initial=vm.load();await settle(requests);await initial;const n=requests.length
 advance(2000);await settle(requests,n);assert.equal(vm.calendarSelection.value,'rolling');assert.equal(vm.calendarYearOptions.value[0],2027);assert.ok(requests.slice(n).some(r=>params(r).get('calendar_range')==='rolling'&&params(r).get('calendar')==='1'));dispose()
})
test('delayed play batches refresh only overlapping calendar ranges and never library distributions',async()=>{
 const {vm,requests,watches,l,advance,dispose}=fixture({at:new Date(2026,11,18,12).getTime()});vm.layout.value=normalizeHomeLayout({calendar:true});const initial=vm.load();await settle(requests);await initial
 vm.chooseCalendar('2025');await settle(requests,requests.length-1);const n=requests.length;advance(60000)
 l.listeningIntervals=[{start:new Date(2025,2,1,12).getTime()/1000,end:new Date(2025,2,1,12,1).getTime()/1000}];listening(watches)();await settle(requests,n)
 const updates=requests.slice(n).filter(r=>params(r).get('calendar')==='1');assert.deepEqual(updates.map(r=>params(r).get('calendar_range')),['2025']);assert.ok(requests.slice(n).every(r=>params(r).get('libraryGenres')==='0'));const m=requests.length;vm.chooseCalendar('rolling');assert.equal(requests.length,m);dispose()
})
test('calendar visibility changes reject in-flight year responses and reload only selected calendar',async()=>{
 const {vm,requests,watches,dispose}=fixture();vm.layout.value=normalizeHomeLayout({calendar:true,sources:false,audioSpecs:false,libraryGenres:false});const initial=vm.load();await settle(requests);await initial
 const n=requests.length;vm.chooseCalendar('2025');const old=requests[n];watches.find(([source])=>typeof source==='function'&&String(source).includes('l.enabledLibraryIds'))[1]();assert.equal(old.signal.aborted,true);old.resolve({calendar:{days:[{date:'old',seconds:999}],years:[2025]}});await flush();assert.equal(vm.data.value.calendar,undefined);await settle(requests,n+1);assert.equal(vm.data.value.calendar.days[0].date,'2025');assert.equal(requests.slice(n+1).filter(r=>params(r).get('calendar')==='1').length,1);dispose()
})

test('hidden regions never request dedicated data on initial load, retry, refresh, period changes or midnight',async()=>{
 const {vm,requests,watches,advance,mount,dispose}=fixture({at:new Date(2026,11,31,23,59,59).getTime()});vm.layout.value=normalizeHomeLayout({listening:false,calendar:false,distribution:false,shelves:['added'],rankEnabled:['genres','composer-ranking']});mount()
 const initial=vm.load();await settle(requests);await initial;assert.equal(requests.length,1);assert.deepEqual(vm.renderRegions.value,['stats','shelves']);assert.equal(vm.summary.value,undefined);assert.deepEqual(vm.charts.value,[])
 changePeriod(vm,watches,'all');vm.chooseCalendar('2026');await vm.load();assert.equal(requests.length,1)
 advance(2000);listening(watches)();await settle(requests,1);assert.equal(requests.length,1)
 watches.find(([source])=>typeof source==='function'&&String(source).includes('l.revision'))[1]();advance(150);await settle(requests,1);assert.equal(requests.length,2)
 watches.find(([source])=>Array.isArray(source)&&source.some(fn=>String(fn).includes('l.albumFavoriteRevision')))[1]();advance(150);await settle(requests,2);assert.equal(requests.length,2)
 watches.find(([source])=>typeof source==='function'&&String(source).includes('l.enabledLibraryIds'))[1]();await settle(requests,2);assert.equal(requests.length,3)
 for(const request of requests){const q=params(request);assert.equal(q.get('shelves'),'added');for(const field of ['summary','rankings','calendar','sources','audioSpecs','libraryGenres','composers'])assert.equal(q.get(field),'0');assert.equal(q.get('rank_keys'),'')}
 dispose()
})
test('region sorting never queries, hidden parent retains children, and enabling queries only its demand',async()=>{
 const {vm,requests,watches,dispose}=fixture({distributions:true});vm.layout.value=normalizeHomeLayout({calendar:true});const initial=vm.load();await settle(requests);await initial;const n=requests.length
 changeLayout(vm,watches,{regionOrder:['distribution','calendar','listening']});assert.deepEqual(vm.renderRegions.value,['stats','shelves','distribution','calendar','listening']);assert.equal(requests.length,n)
 changeLayout(vm,watches,{listening:false,distribution:false,calendar:false});assert.deepEqual(vm.renderRegions.value,['stats','shelves']);assert.equal(vm.summary.value,undefined);assert.equal(vm.data.value.calendar,undefined);assert.equal(vm.data.value.sources,undefined);assert.deepEqual(vm.items('artists'),[]);assert.equal(requests.length,n)
 changeLayout(vm,watches,{rankEnabled:['genres'],sources:false,distributionOrder:['libraryGenres','audioSpecs','sources']});assert.equal(requests.length,n)
 changeLayout(vm,watches,{distribution:true});await settle(requests,n);assert.equal(requests.length,n+1);assert.deepEqual(vm.charts.value.map(c=>c.id),['libraryGenres','audioSpecs']);assert.equal(params(requests[n]).get('sources'),'0');assert.equal(params(requests[n]).get('summary'),'0')
 changeLayout(vm,watches,{listening:true});await settle(requests,n+1);assert.equal(requests.length,n+4);assert.ok(requests.slice(n+1).every(r=>params(r).get('rank_keys')==='genres'&&params(r).get('summary')==='1'&&params(r).get('calendar')==='0'))
 changeLayout(vm,watches,{sources:false,audioSpecs:false,libraryGenres:false});assert.deepEqual(vm.renderRegions.value,['stats','shelves','listening']);assert.equal(requests.length,n+4);dispose()
})
test('hidden and immediately reenabled region ignores previous generation but retains shared response fields',async()=>{
 const {vm,requests,watches,dispose}=fixture({distributions:true});vm.layout.value=normalizeHomeLayout({calendar:true,listening:false,shelves:['added']});const initial=vm.load();requests[0].resolve(resultFor(requests[0]));await flush()
 const old=requests[1];assert.equal(params(old).get('calendar'),'1');assert.equal(params(old).get('libraryGenres'),'1')
 changeLayout(vm,watches,{calendar:false});changeLayout(vm,watches,{calendar:true});assert.equal(old.signal.aborted,false)
 old.resolve({...resultFor(old),calendar:{days:[{date:'obsolete',seconds:99}],years:[1999]}});await flush();assert.equal(vm.data.value.calendar,undefined);assert.equal(vm.data.value.libraryGenres.total,4)
 assert.equal(params(requests[2]).get('calendar'),'1');assert.equal(params(requests[2]).get('libraryGenres'),'0');await settle(requests,2);await initial;assert.equal(vm.data.value.calendar.days[0].date,'rolling');assert.equal(requests.length,3);dispose()
})
test('direct ranking detail remains accessible when its home region is hidden',async()=>{
 const {vm,route,watches,requests,dispose}=fixture();vm.layout.value=normalizeHomeLayout({listening:false,distribution:false,calendar:false,shelves:['added']});route.query.section='genres';watches.find(([source])=>source===vm.section)[1]('genres');assert.deepEqual(vm.renderRegions.value,['listening']);assert.equal(params(requests[0]).get('section'),'genres');requests[0].resolve({summary:{seconds:5,plays:1},genres:{items:[{id:'rock'}]}});await flush();assert.equal(vm.summary.value.seconds,5);assert.equal(vm.items('genres')[0].id,'rock');route.query={};watches.find(([source])=>source===vm.section)[1]('');await settle(requests,1);assert.equal(vm.summary.value,undefined);assert.deepEqual(vm.renderRegions.value,['stats','shelves']);assert.ok(requests.slice(1).every(r=>params(r).get('summary')==='0'));dispose()
})

test('the audio distribution remains visible and only links to a configured destination',()=>{
 const {vm,l,dispose}=fixture({distributions:true})
 const specs=()=>vm.charts.value.find(chart=>chart.id==='audioSpecs')
 assert.equal(specs().field,undefined)
 l.stats.browseTargets={'track.audio.spec':'quality'}
 assert.equal(specs().field,'quality')
 l.stats.browseTargets={}
 assert.equal(specs().field,undefined)
 dispose()
})

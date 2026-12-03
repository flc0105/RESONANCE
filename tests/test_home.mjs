import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {fetchLibraryPages} from '../frontend/src/library-position.js'
const file=await readFile(new URL('../frontend/src/views/HomeView.vue',import.meta.url),'utf8')
const setup=file.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
function fixture(){
  const requests=[],played=[],watches=[],route={query:{}},ref=value=>({value}),computed=fn=>({get value(){return fn()}})
  const l={favorites:['one'],stats:{artists:2,albums:3,tracks:4}},p={current:null,playing:false,playList:items=>played.push(items),toggle:()=>played.push('pause')}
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

test('a delayed playback response does not discard the newer cumulative report',async()=>{
  const {ListeningSession}=await import('../frontend/src/listening.js')
  const {webcrypto}=await import('node:crypto');if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:webcrypto})
  const source=(await readFile(new URL('../frontend/src/playback-source.js',import.meta.url),'utf8')).replace(/^import .*\n/gm,'').replace(/^export /gm,'')
  let now=0;const audio={currentTime:0,playbackRate:1},calls=[],requests=[]
  const useLibrary=()=>({recordPlay:e=>new Promise(resolve=>calls.push({e,resolve}))})
  const api=(...args)=>{requests.push(args);return Promise.resolve({})}
  const tracker=new Function('ListeningSession','performance','useLibrary','api',source+'\nreturn listeningTracker')(ListeningSession,{now:()=>now},useLibrary,api)(audio)
  tracker.select({id:'one',duration:180});tracker.start()
  const at=seconds=>{now=seconds*1000;audio.currentTime=seconds;tracker.sample()}
  at(30);at(45);assert.equal(calls.length,1);assert.equal(calls[0].e.listened,30)
  calls[0].resolve();await new Promise(r=>setTimeout(r,0));const flush=tracker.flush();assert.equal(calls[1].e.listened,45);assert.equal(calls[0].e.session_id,calls[1].e.session_id)
  at(52);tracker.stop();calls[1].resolve();await flush;tracker.pagehide();assert.ok(requests.some(a=>a[2].listened===52&&a[4].keepalive===true))
  tracker.dispose()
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
  const mtime=d=>d.getTime()*1e6
  const played_at=d=>d.toISOString().slice(0,19).replace('T',' ')
  for(const [offset,label] of [[0,'今天'],[-1,'昨天'],[-2,'2 天前'],[-6,'6 天前']]){
    vm.activity.value='added';assert.equal(vm.activityTime({mtime:mtime(localDay(offset))}),label+'添加')
    vm.activity.value='played';assert.equal(vm.activityTime({played_at:played_at(localDay(offset))}),label+'播放')
  }
  vm.activity.value='added';assert.equal(vm.activityTime({mtime:mtime(stamp)}),expected)
  assert.equal(vm.activityTime({mtime:null}),'');assert.equal(vm.activityTime({mtime:'invalid'}),'')
  vm.activity.value='played';assert.equal(vm.activityTime({played_at:played_at(stamp)}),expected)
  assert.equal(vm.activityTime({played_at:'invalid'}),'')
  route.query.section='added';assert.equal(vm.activityTime({mtime:mtime(stamp)}),expected)
  assert.equal(vm.activityTime({mtime:mtime(localDay(0))}),'今天添加')
  route.query.section='played';vm.activity.value='added';assert.equal(vm.activityTime({played_at:played_at(stamp)}),expected)
  assert.equal(vm.activityTime({played_at:played_at(localDay(-1))}),'昨天播放')
})

test('album-list duplicate statistics are commented out while the existing toolbar stays active',async()=>{
  const library=await readFile(new URL('../frontend/src/views/LibraryView.vue',import.meta.url),'utf8')
  const commented=library.match(/<!--\s*(<div v-if="mode==='albums'" class="library-stats">[\s\S]*?)\s*-->/)
  assert.ok(commented)
  for(const field of ['l.stats.albums','l.stats.tracks','l.stats.artists','l.stats.roots.length'])assert.ok(commented[1].includes(field))
  const active=library.replace(/<!--[\s\S]*?-->/g,'')
  assert.doesNotMatch(active,/class="library-stats"/);assert.match(active,/<div v-if="mode==='albums'\|\|mode==='artists'" class="toolbar live-toolbar discovery-toolbar">/)
  assert.match(file,/v-for="s in stats"/)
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

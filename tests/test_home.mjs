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
  const vm=new Function(...Object.keys(args),setup+'\nreturn {stats,load,section,period,activity,items,summary,chooseActivity,more,play,playAlbum,data,error,busy,ratio,duration,rankTarget}')(...Object.values(args))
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


test('recent album playback uses all album tracks and cancels an obsolete request',async()=>{
  const {vm,requests,played}=fixture()
  const first=vm.playAlbum({id:'old'}),second=vm.playAlbum({id:'new'})
  assert.equal(requests[0].signal.aborted,true);assert.match(requests[1].path,/album=new/)
  requests[0].resolve({items:[{id:'old-song'}],total:1});await first
  requests[1].resolve({items:[{id:'a'},{id:'b'}],total:3});await new Promise(r=>setTimeout(r,0));assert.match(requests[2].path,/offset=2/)
  requests[2].resolve({items:[{id:'c'}],total:3});await second
  assert.deepEqual(played,[[{id:'a'},{id:'b'},{id:'c'}]])
  const third=vm.playAlbum({id:'new'});vm.play({id:'direct'});requests[3].resolve({items:[{id:'late'}],total:1});await third
  assert.deepEqual(played[1],[{id:'direct'}]);assert.equal(played.length,2)
  assert.match(file,/class="card-title"[^>]*:to="rankTarget\('albums',t\)"/)
})

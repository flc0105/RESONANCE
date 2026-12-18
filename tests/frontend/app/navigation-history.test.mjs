import {createMoreNavigation,isMoreRoute} from '../../../frontend/src/app/shell/more-navigation.js'
import {readFile} from 'node:fs/promises'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {createNavigationHistory} from '../../../frontend/src/app/navigation-history.js'

// A controlled RouterHistory adapter: successful push/replace and pop (including rejected pop).
// Native traversal is intentionally not deduplicated by the adapter.
function setup(initial=['/home'],start=initial.length-1,bounded=false){
  const stack=initial.slice(),listeners=new Set(),after=new Set(),moves=[]
  let cursor=start,route={fullPath:stack[cursor]}
  const history={
    push(path){stack.splice(cursor+1);stack.push(path);cursor++},
    replace(path){stack[cursor]=path},
    listen(fn){listeners.add(fn);return ()=>listeners.delete(fn)}
  }
  function done(path,failure){const from=route,to={fullPath:path};if(!failure){route=to;router.currentRoute.value=to}after.forEach(fn=>fn(to,from,failure))}
  function native(delta,reject=false){
    const next=cursor+delta;if(next<0||next>=stack.length)return
    const from=stack[cursor],to=stack[next];listeners.forEach(fn=>fn(to,from,{delta}));if(!reject)cursor=next
    done(to,reject?new Error('aborted'):undefined)
  }
  const router={options:{history},currentRoute:{value:route},resolve:path=>({fullPath:path}),afterEach(fn){after.add(fn);return ()=>after.delete(fn)},go(delta){moves.push(delta);native(delta)}}
  const originalPush=history.push,originalReplace=history.replace
  const nav=createNavigationHistory(router,{bounded})
  const visit=(path,replace=false)=>{history[replace?'replace':'push'](path);done(path)}
  return {nav,visit,native,moves,route:()=>route.fullPath,stack,history,originalPush,originalReplace,listeners,after,fail:path=>done(path,new Error('aborted'))}
}
test('shell arrows skip older duplicate visits in both directions without rewriting native history',()=>{
  const f=setup();for(const path of ['/albums','/artists/7','/albums','/artists/8'])f.visit(path)
  f.nav.back();assert.equal(f.route(),'/albums');f.nav.back();assert.equal(f.route(),'/artists/7');f.nav.back();assert.equal(f.route(),'/home')
  assert.deepEqual(f.moves,[-1,-1,-2]);f.nav.forward();assert.equal(f.route(),'/artists/7');f.nav.forward();assert.equal(f.route(),'/albums');f.nav.forward();assert.equal(f.route(),'/artists/8')
  assert.deepEqual(f.moves,[-1,-1,-2,2,1,1]);f.nav.forward();assert.equal(f.moves.length,6)
  assert.deepEqual(f.stack,['/home','/albums','/artists/7','/albums','/artists/8'])
  f.native(-3);assert.equal(f.route(),'/albums');f.nav.forward();assert.equal(f.route(),'/artists/7');f.nav.forward();assert.equal(f.route(),'/albums');f.nav.forward();assert.equal(f.route(),'/artists/8')
})
test('replace preserves the physical slot, full path differentiates IDs and query, and new visits truncate the forward branch',()=>{
  const f=setup();f.visit('/albums/a');f.visit('/albums/b');f.visit('/info?id=1');f.visit('/credits?id=1',true);f.visit('/info?id=2')
  f.nav.back();assert.equal(f.route(),'/credits?id=1');f.nav.back();assert.equal(f.route(),'/albums/b');f.visit('/albums/a');f.nav.back();assert.equal(f.route(),'/albums/b');f.nav.back();assert.equal(f.route(),'/home');f.nav.forward();assert.equal(f.route(),'/albums/b');f.nav.forward();assert.equal(f.route(),'/albums/a');f.nav.forward();assert.equal(f.route(),'/albums/a')
  assert.deepEqual(f.stack,['/home','/albums/a','/albums/b','/albums/a'])
})
test('unknown pre-mount history is traversed one step, rejected navigation does not add records, disposal restores adapters',()=>{
  const f=setup(['/old','/home','/forward'],1);f.nav.back();assert.equal(f.route(),'/old');f.nav.forward();assert.equal(f.route(),'/home');f.nav.forward();assert.equal(f.route(),'/forward')
  f.native(-1,true);assert.equal(f.route(),'/forward');f.fail('/failed');f.nav.back();assert.equal(f.route(),'/home');f.visit('/new');f.nav.forward();assert.equal(f.route(),'/new')
  f.nav.dispose();assert.equal(f.history.push,f.originalPush);assert.equal(f.history.replace,f.originalReplace);assert.equal(f.listeners.size,0);assert.equal(f.after.size,0)
  const other=setup(['/downloads'],0,true);other.nav.back();other.nav.forward();assert.deepEqual(other.moves,[]);other.visit('/queue');other.nav.back();assert.equal(other.route(),'/downloads');other.nav.back();assert.deepEqual(other.moves,[-1])
})
test('application shell owns history lifecycle and both arrows use it',()=>{
  const app=readFileSync(new URL('../../../frontend/src/app/App.vue',import.meta.url),'utf8'),header=readFileSync(new URL('../../../frontend/src/app/shell/ShellHeader.vue',import.meta.url),'utf8')
  assert.match(app,/createNavigationHistory\(router,\{bounded:offline\}\)/);assert.match(app,/onUnmounted\(navigationHistory.dispose\)/)
  assert.match(header,/@click="navigationHistory.back\(\)"/);assert.match(header,/@click="navigationHistory.forward\(\)"/)
})

const groups=[{label:'LIBRARY',items:[['/home'],['/folders'],['/albums'],['/artists'],['/composers'],['/downloads']]},{label:'PLAYLISTS',items:[['/playlists']]},{label:'PLAYBACK',items:[['/now-playing'],['/lyrics'],['/credits'],['/queue']]},{label:'MANAGEMENT',items:[['/settings']]},{label:'EXTENSIONS',items:[['/extensions/qobuz_downloader/download']]}]
const mobile=[['/home'],['/folders'],['/lyrics'],['/menu']]
const plugin='/extensions/qobuz_downloader/download'
function moreFixture({offline=false,stored=new Map(),start=offline?'/downloads':'/home',onMobile=true}={}){
 let available=groups,hidden=[],small=onMobile,route,more,id=0,inner=null,tabs=offline?[['/downloads'],['/now-playing'],['/lyrics'],['/menu']]:mobile
 const timers=new Map(),eventTarget=new EventTarget()
 const resolve=fullPath=>({fullPath,path:fullPath.split(/[?#]/)[0],href:fullPath})
 route=resolve(start)
 const pane=new EventTarget();Object.assign(pane,{scrollTop:0,scrollHeight:1000,clientHeight:200,scrollTo(x,y){this.scrollTop=y}})
 pane.querySelector=selector=>selector==='[data-more-scroll]'?inner:null
 const storage={getItem:k=>stored.get(k),setItem:(k,v)=>stored.set(k,v)}
 function go(path){const from=route.fullPath;route=resolve(path);if(from!==path)more.routeChanged(path,from)}
 const router={resolve,push:async path=>go(path)}
 more=createMoreNavigation({storage,offline,router,getRoute:()=>route,getGroups:()=>available,getVisibleGroups:()=>available.map(g=>({...g,items:g.items.filter(n=>!hidden.includes(n[0]))})),getMobile:()=>tabs,getPane:()=>pane,isMobile:()=>small,eventTarget,schedule:fn=>{timers.set(++id,fn);return id},unschedule:id=>timers.delete(id)})
 function tick(){const first=timers.entries().next().value;if(first){timers.delete(first[0]);first[1]()}}
 const click=()=>more.open({button:0,preventDefault(){}})
 return {more,go,click,pane,tick,timers,eventTarget,stored,setInner:value=>inner=value,route:()=>route.fullPath,resize:v=>small=v,hide:path=>hidden.push(path),removePlugin:()=>available=available.filter(g=>g.label!=='EXTENSIONS'),setTabs:paths=>tabs=paths.map(path=>[path])}
}
test('More remembers a child route and its scroll; tapping active More returns to the menu scroll',async()=>{
 const f=moreFixture();await f.click();assert.equal(f.route(),'/menu');f.pane.scrollTop=120
 f.go('/artists/artist-id?sort=release');f.pane.scrollTop=440
 f.go('/home');assert.equal(f.pane.scrollTop,0);assert.equal(f.more.target(),'/artists/artist-id?sort=release')
 await f.click();f.tick();assert.equal(f.route(),'/artists/artist-id?sort=release');assert.equal(f.pane.scrollTop,440);assert.equal(f.more.active(),true)
 await f.click();f.tick();assert.equal(f.route(),'/menu');assert.equal(f.pane.scrollTop,120)
 f.go('/folders');await f.click();f.tick();assert.equal(f.route(),'/menu');assert.equal(f.pane.scrollTop,120);f.more.dispose()
})
test('restore waits for async content, and user interaction or navigation cancels pending restoration',async()=>{
 const f=moreFixture();f.go('/settings');f.pane.scrollTop=550;f.go('/home');f.pane.scrollHeight=250
 await f.click();f.tick();assert.equal(f.pane.scrollTop,0);assert.equal(f.timers.size,1)
 f.pane.scrollHeight=900;f.tick();assert.equal(f.pane.scrollTop,550);assert.equal(f.timers.size,0)
 f.go('/home');f.pane.scrollHeight=250;await f.click();f.tick();f.pane.dispatchEvent(new Event('wheel'));f.pane.scrollHeight=900;f.tick();assert.equal(f.pane.scrollTop,0);assert.equal(f.timers.size,0)
 f.pane.scrollTop=530;f.go('/home');f.pane.scrollHeight=250;await f.click();f.tick();f.go('/folders');f.pane.scrollHeight=900;f.tick();assert.equal(f.pane.scrollTop,0);assert.equal(f.timers.size,0);f.more.dispose()
})
test('pagehide saves the route across mounts; desktop and offline state do not overwrite online memory',async()=>{
 const f=moreFixture();f.go('/settings');f.pane.scrollTop=320;f.eventTarget.dispatchEvent(new Event('pagehide'));f.more.dispose()
 const desktop=moreFixture({stored:f.stored,onMobile:false});desktop.go('/albums');desktop.pane.scrollTop=80;desktop.go('/home');desktop.more.dispose()
 const local=moreFixture({stored:f.stored,offline:true});local.go('/queue');local.pane.scrollTop=250;local.go('/downloads');assert.equal(local.more.target(),'/queue');local.more.dispose()
 const next=moreFixture({stored:f.stored});await next.click();next.tick();assert.equal(next.route(),'/settings');assert.equal(next.pane.scrollTop,320);next.more.dispose()
})
test('removed plugins, unknown routes and primary tabs cannot be restored by More',async()=>{
 const f=moreFixture();f.go(plugin);f.pane.scrollTop=250;f.go('/home');f.removePlugin();assert.equal(f.more.target(),'/menu');await f.click();assert.equal(f.route(),'/menu');f.more.dispose()
 assert.equal(isMoreRoute('/albums/a',groups,mobile),true);assert.equal(isMoreRoute('/artists/a/b',groups,mobile),false);assert.equal(isMoreRoute('/home',groups,mobile),false);assert.equal(isMoreRoute('/folders',groups,mobile),false);assert.equal(isMoreRoute('/unknown',groups,mobile),false)
 const bad=moreFixture({stored:new Map([['resonance.mobileMore.v1',JSON.stringify({path:'//example.com',top:400})]])});assert.equal(bad.more.target(),'/menu');bad.more.dispose()
})
test('shorter page restore clamps after bounded retries, modified clicks and disposal retain normal behavior',async()=>{
 const f=moreFixture();f.go('/settings');f.pane.scrollTop=650;f.go('/home');f.pane.scrollHeight=400
 let prevented=false;await f.more.open({button:0,ctrlKey:true,preventDefault(){prevented=true}});assert.equal(prevented,false);assert.equal(f.route(),'/home')
 await f.click();for(let i=0;i<70;i++)f.tick();assert.equal(f.pane.scrollTop,200);assert.equal(f.timers.size,0)
 f.go('/home');f.pane.scrollHeight=200;await f.click();f.tick();assert.equal(f.timers.size,1);f.more.dispose();assert.equal(f.timers.size,0)
})
test('App owns the More history and retains the normal playback links for the other mobile tabs',async()=>{
 const read=path=>readFile(new URL('../../../frontend/src/app/'+path,import.meta.url),'utf8')
 const app=await read('App.vue'),nav=await read('shell/MobileNavigation.vue')
 assert.match(app,/watch\(\(\)=>r.fullPath,more.routeChanged,\{flush:'sync'\}\)/);assert.match(app,/onUnmounted\(more.dispose\)/);assert.match(app,/<MobileNavigation :mobile="mobile" :more="more"\/>/)
 assert.match(nav,/@click="more.open"/);assert.match(nav,/:to="playbackLink\(r,n\[0\]\)"/);assert.match(nav,/:replace="replacePlaybackLink/)
})


test('More saves the outgoing independent panel and restores the newly mounted panel, not main or a detached element',async()=>{
 const f=moreFixture();f.go('/credits');const outgoing={scrollTop:420,scrollHeight:1000,clientHeight:200};f.setInner(outgoing)
 f.go('/home');f.setInner(null);assert.equal(f.more.target(),'/credits');assert.equal(f.pane.scrollTop,0)
 await f.click();const incoming={scrollTop:0,scrollHeight:200,clientHeight:200};f.setInner(incoming);f.tick();assert.equal(incoming.scrollTop,0);assert.equal(f.timers.size,1)
 incoming.scrollHeight=900;f.tick();assert.equal(incoming.scrollTop,420);assert.equal(outgoing.scrollTop,420);assert.equal(f.pane.scrollTop,0)
 f.go('/home');f.setInner(null);await f.click();const third={scrollTop:0,scrollHeight:200,clientHeight:200};f.setInner(third);f.tick();f.pane.dispatchEvent(new Event('touchstart'));third.scrollHeight=900;f.tick();assert.equal(third.scrollTop,0);assert.equal(f.timers.size,0)
 f.more.dispose()
})

test('More keeps hidden direct routes active but never restores a hidden entry or detail',async()=>{
 const f=moreFixture();f.go('/composers/a');f.pane.scrollTop=300;f.go('/home');f.hide('/composers');assert.equal(f.more.target(),'/menu');await f.click();assert.equal(f.route(),'/menu')
 f.go('/composers/a');assert.equal(f.more.active(),true);assert.equal(f.more.target(),'/menu');await f.click();assert.equal(f.route(),'/menu');f.more.dispose()
})


test('More reads live bottom tabs and never restores a promoted detail; demoted routes remain reachable',async()=>{
 const f=moreFixture();f.go('/albums/a?sort=release');f.pane.scrollTop=380;f.go('/home');assert.equal(f.more.target(),'/albums/a?sort=release')
 f.setTabs(['/home','/albums','/lyrics','/menu']);assert.equal(f.more.target(),'/menu');f.go('/albums/a');assert.equal(f.more.active(),false);await f.click();assert.equal(f.route(),'/menu')
 f.go('/folders');assert.equal(f.more.active(),true);f.pane.scrollTop=210;f.go('/albums');assert.equal(f.more.target(),'/folders');await f.click();f.tick();assert.equal(f.pane.scrollTop,210)
 f.setTabs(['/home','/folders','/lyrics','/menu']);assert.equal(f.more.active(),false);assert.equal(f.more.target(),'/menu');f.more.dispose()
})
test('More scroll restoration stops if the destination is promoted while waiting for content',async()=>{
 const f=moreFixture();f.go('/artists/a');f.pane.scrollTop=450;f.go('/home');f.pane.scrollHeight=200;await f.click();f.tick();assert.equal(f.timers.size,1)
 f.setTabs(['/home','/artists','/lyrics','/menu']);f.pane.scrollHeight=1000;f.tick();assert.equal(f.pane.scrollTop,0);assert.equal(f.timers.size,0);assert.equal(f.more.active(),false);f.more.dispose()
})

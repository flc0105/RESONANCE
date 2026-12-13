import test from 'node:test'
import assert from 'node:assert/strict'
import {createMoreNavigation,isMoreRoute} from '../frontend/src/app/shell/more-navigation.js'
import {readFile} from 'node:fs/promises'
const groups=[{label:'LIBRARY',items:[['/home'],['/folders'],['/albums'],['/artists'],['/composers'],['/downloads']]},{label:'PLAYLISTS',items:[['/playlists']]},{label:'PLAYBACK',items:[['/now-playing'],['/lyrics'],['/credits'],['/queue']]},{label:'MANAGEMENT',items:[['/settings']]},{label:'EXTENSIONS',items:[['/extensions/qobuz_downloader/download']]}]
const mobile=[['/home'],['/folders'],['/lyrics'],['/menu']]
const plugin='/extensions/qobuz_downloader/download'
function setup({offline=false,stored=new Map(),start=offline?'/downloads':'/home',onMobile=true}={}){
 let available=groups,small=onMobile,route,more,id=0,inner=null
 const timers=new Map(),eventTarget=new EventTarget()
 const resolve=fullPath=>({fullPath,path:fullPath.split(/[?#]/)[0],href:fullPath})
 route=resolve(start)
 const pane=new EventTarget();Object.assign(pane,{scrollTop:0,scrollHeight:1000,clientHeight:200,scrollTo(x,y){this.scrollTop=y}})
 pane.querySelector=selector=>selector==='[data-more-scroll]'?inner:null
 const storage={getItem:k=>stored.get(k),setItem:(k,v)=>stored.set(k,v)}
 function go(path){const from=route.fullPath;route=resolve(path);if(from!==path)more.routeChanged(path,from)}
 const router={resolve,push:async path=>go(path)}
 more=createMoreNavigation({storage,offline,router,getRoute:()=>route,getGroups:()=>available,mobile:offline?[['/downloads'],['/now-playing'],['/lyrics'],['/menu']]:mobile,getPane:()=>pane,isMobile:()=>small,eventTarget,schedule:fn=>{timers.set(++id,fn);return id},unschedule:id=>timers.delete(id)})
 function tick(){const first=timers.entries().next().value;if(first){timers.delete(first[0]);first[1]()}}
 const click=()=>more.open({button:0,preventDefault(){}})
 return {more,go,click,pane,tick,timers,eventTarget,stored,setInner:value=>inner=value,route:()=>route.fullPath,resize:v=>small=v,removePlugin:()=>available=available.filter(g=>g.label!=='EXTENSIONS')}
}
test('More remembers a child route and its scroll; tapping active More returns to the menu scroll',async()=>{
 const f=setup();await f.click();assert.equal(f.route(),'/menu');f.pane.scrollTop=120
 f.go('/artists/artist-id?sort=release');f.pane.scrollTop=440
 f.go('/home');assert.equal(f.pane.scrollTop,0);assert.equal(f.more.target(),'/artists/artist-id?sort=release')
 await f.click();f.tick();assert.equal(f.route(),'/artists/artist-id?sort=release');assert.equal(f.pane.scrollTop,440);assert.equal(f.more.active(),true)
 await f.click();f.tick();assert.equal(f.route(),'/menu');assert.equal(f.pane.scrollTop,120)
 f.go('/folders');await f.click();f.tick();assert.equal(f.route(),'/menu');assert.equal(f.pane.scrollTop,120);f.more.dispose()
})
test('restore waits for async content, and user interaction or navigation cancels pending restoration',async()=>{
 const f=setup();f.go('/settings');f.pane.scrollTop=550;f.go('/home');f.pane.scrollHeight=250
 await f.click();f.tick();assert.equal(f.pane.scrollTop,0);assert.equal(f.timers.size,1)
 f.pane.scrollHeight=900;f.tick();assert.equal(f.pane.scrollTop,550);assert.equal(f.timers.size,0)
 f.go('/home');f.pane.scrollHeight=250;await f.click();f.tick();f.pane.dispatchEvent(new Event('wheel'));f.pane.scrollHeight=900;f.tick();assert.equal(f.pane.scrollTop,0);assert.equal(f.timers.size,0)
 f.pane.scrollTop=530;f.go('/home');f.pane.scrollHeight=250;await f.click();f.tick();f.go('/folders');f.pane.scrollHeight=900;f.tick();assert.equal(f.pane.scrollTop,0);assert.equal(f.timers.size,0);f.more.dispose()
})
test('pagehide saves the route across mounts; desktop and offline state do not overwrite online memory',async()=>{
 const f=setup();f.go('/settings');f.pane.scrollTop=320;f.eventTarget.dispatchEvent(new Event('pagehide'));f.more.dispose()
 const desktop=setup({stored:f.stored,onMobile:false});desktop.go('/albums');desktop.pane.scrollTop=80;desktop.go('/home');desktop.more.dispose()
 const local=setup({stored:f.stored,offline:true});local.go('/queue');local.pane.scrollTop=250;local.go('/downloads');assert.equal(local.more.target(),'/queue');local.more.dispose()
 const next=setup({stored:f.stored});await next.click();next.tick();assert.equal(next.route(),'/settings');assert.equal(next.pane.scrollTop,320);next.more.dispose()
})
test('removed plugins, unknown routes and primary tabs cannot be restored by More',async()=>{
 const f=setup();f.go(plugin);f.pane.scrollTop=250;f.go('/home');f.removePlugin();assert.equal(f.more.target(),'/menu');await f.click();assert.equal(f.route(),'/menu');f.more.dispose()
 assert.equal(isMoreRoute('/albums/a',groups,mobile),true);assert.equal(isMoreRoute('/artists/a/b',groups,mobile),false);assert.equal(isMoreRoute('/home',groups,mobile),false);assert.equal(isMoreRoute('/folders',groups,mobile),false);assert.equal(isMoreRoute('/unknown',groups,mobile),false)
 const bad=setup({stored:new Map([['resonance.mobileMore.v1',JSON.stringify({path:'//example.com',top:400})]])});assert.equal(bad.more.target(),'/menu');bad.more.dispose()
})
test('shorter page restore clamps after bounded retries, modified clicks and disposal retain normal behavior',async()=>{
 const f=setup();f.go('/settings');f.pane.scrollTop=650;f.go('/home');f.pane.scrollHeight=400
 let prevented=false;await f.more.open({button:0,ctrlKey:true,preventDefault(){prevented=true}});assert.equal(prevented,false);assert.equal(f.route(),'/home')
 await f.click();for(let i=0;i<70;i++)f.tick();assert.equal(f.pane.scrollTop,200);assert.equal(f.timers.size,0)
 f.go('/home');f.pane.scrollHeight=200;await f.click();f.tick();assert.equal(f.timers.size,1);f.more.dispose();assert.equal(f.timers.size,0)
})
test('App owns the More history and retains the normal playback links for the other mobile tabs',async()=>{
 const read=path=>readFile(new URL('../frontend/src/app/'+path,import.meta.url),'utf8')
 const app=await read('App.vue'),nav=await read('shell/MobileNavigation.vue')
 assert.match(app,/watch\(\(\)=>r.fullPath,more.routeChanged,\{flush:'sync'\}\)/);assert.match(app,/onUnmounted\(more.dispose\)/);assert.match(app,/<MobileNavigation :mobile="mobile" :more="more"\/>/)
 assert.match(nav,/@click="more.open"/);assert.match(nav,/:to="playbackLink\(r,n\[0\]\)"/);assert.match(nav,/:replace="replacePlaybackLink/)
})


test('More saves the outgoing independent panel and restores the newly mounted panel, not main or a detached element',async()=>{
 const f=setup();f.go('/credits');const outgoing={scrollTop:420,scrollHeight:1000,clientHeight:200};f.setInner(outgoing)
 f.go('/home');f.setInner(null);assert.equal(f.more.target(),'/credits');assert.equal(f.pane.scrollTop,0)
 await f.click();const incoming={scrollTop:0,scrollHeight:200,clientHeight:200};f.setInner(incoming);f.tick();assert.equal(incoming.scrollTop,0);assert.equal(f.timers.size,1)
 incoming.scrollHeight=900;f.tick();assert.equal(incoming.scrollTop,420);assert.equal(outgoing.scrollTop,420);assert.equal(f.pane.scrollTop,0)
 f.go('/home');f.setInner(null);await f.click();const third={scrollTop:0,scrollHeight:200,clientHeight:200};f.setInner(third);f.tick();f.pane.dispatchEvent(new Event('touchstart'));third.scrollHeight=900;f.tick();assert.equal(third.scrollTop,0);assert.equal(f.timers.size,0)
 f.more.dispose()
})

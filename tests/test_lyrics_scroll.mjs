import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import test from 'node:test'
const source=readFileSync(new URL('../frontend/src/features/playback/PlaybackView.vue',import.meta.url),'utf8')
const css=readFileSync(new URL('../frontend/src/shared/styles/runtime.css',import.meta.url),'utf8')
const shared=readFileSync(new URL('../frontend/src/features/playback/synced-lyrics.js',import.meta.url),'utf8')
const linesComponent=readFileSync(new URL('../frontend/src/features/playback/components/SyncedLyricLines.vue',import.meta.url),'utf8')
const sidebar=readFileSync(new URL('../frontend/src/features/playback/components/SidebarLyrics.vue',import.meta.url),'utf8')
const root=readFileSync(new URL('../frontend/src/app/App.vue',import.meta.url),'utf8')
const app=readFileSync(new URL('../frontend/src/app/shell/PlaybackSidebar.vue',import.meta.url),'utf8')
const sidebarState=readFileSync(new URL('../frontend/src/app/shell/sidebar-state.js',import.meta.url),'utf8')
const functions=shared.slice(shared.indexOf('export function scrollActiveLyric(')).replace('export function','function')
function fixture(){
 const calls=[]
 const box={scrollTop:30,clientHeight:300,getBoundingClientRect:()=>({top:200}),scrollTo:o=>calls.push(['lines',o]),querySelector:()=>({getBoundingClientRect:()=>({top:600,height:50})})}
 const follow={value:true},active={value:10}
 const scrollActiveLyric=new Function('matchMedia',functions+'\nreturn scrollActiveLyric')(()=>({matches:true}))
 const scroll=(compact=false)=>scrollActiveLyric(box,follow.value,active.value,compact)
 return {calls,follow,active,scroll}
}
test('both layouts follow only the lyrics list; manual scroll pauses following',()=>{
 const f=fixture();f.scroll();assert.deepEqual(f.calls,[['lines',{top:325,behavior:'auto'}]])
 f.follow.value=false;f.scroll();assert.equal(f.calls.length,1)
 f.follow.value=true;f.scroll();assert.equal(f.calls.length,2)
 f.active.value=-1;f.scroll();assert.equal(f.calls.length,2)
})
test('mobile and desktop retain separate scroll layouts and share the tools component',()=>{
 const mobile=source.slice(source.indexOf('<div v-if="isMobileLyrics" class="lyrics-workspace"'),source.indexOf('<div v-else class="lyrics-stage"'))
 const desktop=source.slice(source.indexOf('<div v-else class="lyrics-stage"'),source.indexOf('</template><template v-else-if="mode===\'info\'&&t">'))
 assert.match(mobile,/<LyricTools :track="t" floating/)
 assert.match(mobile,/<div class="lyric-left">[\s\S]*<div class="lyric-right"><SyncedLyricLines ref="scroller"[^>]* mobile\/>/)
 assert.match(linesComponent,/@wheel.passive="pauseFollow" @touchstart.passive="!mobile&&pauseFollow\(\)" @touchmove.passive="mobile&&pauseFollow\(\)"/)
 assert.match(desktop,/<SyncedLyricLines ref="scroller"[^>]*v-model:follow="follow"/)
 assert.doesNotMatch(source,/lyricViewport|pauseLyricFollow/)
 assert.doesNotMatch(mobile,/toolsExpanded|class="lyric-tools"|lyric-tools-expand/)
 assert.match(desktop,/<LyricTools :track="t" :follow="follow"/)
 for(const layout of [mobile,desktop]){assert.match(layout,/@toggle-follow="follow=!follow"/);assert.match(layout,/@adjust-offset="adjustOffset"/)}
 assert.match(desktop,/class="lyric-header"/);assert.doesNotMatch(desktop,/class="lyric-footer"|同文件双行 LRC|可在设置中配置独立歌词目录/)
 assert.doesNotMatch(desktop,/lyric-tools|floating/)
 assert.match(source,/isMobileLyrics.value=event.matches/)
})
test('floating mobile tool leaves the scroll viewport intact and clears the last lyric',()=>{
 const extra=css.split('/* The mobile header stays outside the lyric scroller, including when following. */')[1]
 const tools=readFileSync(new URL('../frontend/src/features/playback/components/LyricTools.vue',import.meta.url),'utf8')
 assert.match(extra,/@media\(max-width:740px\)\{/)
 assert.match(extra,/padding:5px 0 66px!important/)
 assert.match(extra,/\.lyrics-stage\{[^}]*overflow:hidden/)
 assert.match(extra,/\.lyric-left\{[^}]*flex:none/)
 assert.match(extra,/\.live-lyrics\{[^}]*overflow:auto/)
 assert.match(tools,/@media\(max-width:740px\)\{[\s\S]*\.lyric-toolbar\.floating\{position:absolute;/)
 assert.match(tools,/backdrop-filter:var\(--media-glass-filter\)/);assert.match(readFileSync(new URL('../frontend/src/shared/styles/ui.css',import.meta.url),'utf8'),/--media-glass-filter:blur\(10px\)/)
 assert.doesNotMatch(source,/toolsExpanded|lyric-tools-collapse|lyric-tools-expand/)
 assert.match(linesComponent,/watch\(\(\)=>props.translation,\(\)=>\{if\(props.mobile\|\|props.compact\)nextTick\(scroll\)\}\)/)
})

// Exercise the actual shared view handlers and ordered online resource writes.
import {readOnlineLyrics,saveOnlineLyricOffset} from '../frontend/src/features/playback/lyrics-resource.js'
const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
function sharedFixture({workspace,target,player,isCurrent,onError,api,session={override:ref(null)}}){
 let dispose
 const useSyncedLyrics=new Function('ref','computed','onScopeDispose',shared.replace(/^import[^\n]*\n/m,'').replaceAll('export function','function').replace('export const lyricSessionKey','const lyricSessionKey')+'\nreturn useSyncedLyrics')(ref,computed,fn=>dispose=fn)
 return {...useSyncedLyrics({workspace,target,player,isCurrent,onError,api,session}),session,dispose:()=>dispose()}
}
function offsetFixture(workspace){
 const target=ref('a'),errors=[],p={position:0,seek:()=>{}}
 const api=()=>assert.fail('unexpected network')
 const state=sharedFixture({target,isCurrent:ref(true),player:p,workspace,api,onError:e=>errors.push(e.message)})
 return {...state,target,p,errors,load(){state.resetLyrics();return state.loadLyrics(target.value)}}
}
test('stored adjustment restores per track, preserves lyric replacement and resets to zero',async()=>{
 const stored={a:500,b:-250},calls=[]
 const f=offsetFixture({lyrics:async id=>({lines:[{time_ms:1000,text:id}],offset_ms:stored[id]||0}),saveLyricOffset:async(id,ms)=>{calls.push([id,ms]);stored[id]=ms}})
 await f.load();assert.equal(f.offset.value,.5)
 f.adjustOffset(.25);f.adjustOffset(.25);assert.equal(f.offset.value,1);assert.deepEqual(calls,[['a',750],['a',1000]])
 f.applyLyricsResult({lines:[{time_ms:500,text:'temporary'}],offset_ms:500});assert.equal(f.offset.value,1)
 f.adjustOffset(-.25);await f.load();assert.equal(f.offset.value,.75);assert.equal(f.lyrics.value.lines[0].text,'temporary')
 f.target.value='b';await f.load();assert.equal(f.offset.value,-.25);f.adjustOffset(.25);assert.equal(stored.b,0)
 f.session.override.value=null;f.target.value='a';await f.load();assert.equal(f.offset.value,.75)
})
test('late lyric loads cannot overwrite the selected track and offline uses snapshot only',async()=>{
 let finish;const slow=new Promise(r=>finish=r)
 const f=offsetFixture({lyrics:id=>id==='a'?slow:Promise.resolve({lines:[],offset_ms:-250}),saveLyricOffset:null})
 const old=f.load();f.adjustOffset(.25);assert.equal(f.offset.value,0)
 f.target.value='b';await f.load();finish({lines:[],offset_ms:500});await old
 assert.equal(f.offset.value,-.25);f.adjustOffset(.25);assert.equal(f.offset.value,0);assert.equal(f.errors.length,0)
})
test('offset saves are ordered, a read waits for pending writes, and failures do not block later saves',async()=>{
 const calls=[];let finish;const gate=new Promise(r=>finish=r);let saved=0
 const api=async(path,method,body)=>{calls.push([path,method,body]);if(method==='PUT'){if(body.offset_ms===250)await gate;if(body.offset_ms===500)throw Error('failed');saved=body.offset_ms;return {offset_ms:saved}}return {offset_ms:saved}}
 const a=saveOnlineLyricOffset('a/b',250,api),b=saveOnlineLyricOffset('a/b',500,api),c=saveOnlineLyricOffset('a/b',750,api);const rejection=assert.rejects(b,/failed/);const read=readOnlineLyrics('a/b',api)
 await new Promise(r=>setTimeout(r,0));assert.equal(calls.length,1);finish();await a;await rejection;await c
 assert.deepEqual(await read,{offset_ms:750});assert.deepEqual(calls.map(x=>[x[0],x[2]?.offset_ms]),[['/lyrics/a%2Fb/offset',250],['/lyrics/a%2Fb/offset',500],['/lyrics/a%2Fb/offset',750],['/lyrics/a%2Fb',undefined]])
})
test('save failure is visible without discarding current adjustment',async()=>{
 const f=offsetFixture({lyrics:async()=>({lines:[],offset_ms:0}),saveLyricOffset:async()=>{throw Error('write failed')}})
 await f.load();f.adjustOffset(.25);await new Promise(r=>setTimeout(r,0));assert.equal(f.offset.value,.25);assert.deepEqual(f.errors,['歌词偏移保存失败：write failed'])
})

// Execute the actual App sidebar state against the shared lyric resource.
function sidebarFixture({workspace,p}){
 const ready=ref(true),auth=ref(true),mustChange=ref(false),wide=ref(false),rightVisible=ref(true),rightbarDesktop=ref(true),sidebarView=ref('queue');let run,state
 const watch=(sources,fn)=>{run=()=>fn(sources.map(get=>typeof get==='function'?get():get.value))}
 const lyricSession={override:ref(null)}
 const useSyncedLyrics=args=>{state=sharedFixture(args);return state}
 const setup=sidebarState.replace(/^import .*\n/gm,'').replace(/^export /gm,'')
 const result=new Function('computed','watch','p','workspace','api','useSyncedLyrics','ready','auth','mustChange','wide','rightVisible','rightbarDesktop','sidebarView','lyricSession',setup+'\nreturn useSidebarLyrics({p,workspace,ready,auth,mustChange,wide,rightVisible,rightbarDesktop,sidebarView,lyricSession})')(computed,watch,p,workspace,()=>{},useSyncedLyrics,ready,auth,mustChange,wide,rightVisible,rightbarDesktop,sidebarView,lyricSession)
 return {...result,sidebarView,rightVisible,rightbarDesktop,wide,auth,run:()=>run(),state}
}
test('sidebar loads only visible lyrics or an empty queue, with no playback clock in queue mode',async()=>{
 const calls=[],seeks=[];let pos=0,positionReads=0
 const p={current:{id:'a'},upNext:[{id:'b'}],get position(){positionReads++;return pos},seek:v=>seeks.push(v)}
 const workspace={lyrics:async id=>{calls.push(id);return {offset_ms:500,lines:id==='empty'?[]:[{time_ms:1000,text:id},{time_ms:2000,text:'next'}]}}}
 const f=sidebarFixture({workspace,p})
 await f.run();assert.deepEqual(calls,[]);assert.equal(f.sidebarBothEmpty.value,false)
 p.upNext=[];await f.run();assert.deepEqual(calls,['a']);assert.equal(f.sidebarHasLines.value,true);assert.equal(f.sidebarBothEmpty.value,false);assert.equal(positionReads,0)
 f.sidebarView.value='lyrics';await f.run();pos=1.5;assert.equal(f.sidebarActive.value,1);f.sidebarSeekLine({time_ms:1000});assert.deepEqual(seeks,[.5]);f.sidebarFollow.value=false;assert.equal(f.sidebarFollow.value,false)
 p.current={id:'empty'};await f.run();assert.equal(f.sidebarBothEmpty.value,true);assert.equal(f.sidebarHasLines.value,false);assert.equal(f.sidebarFollow.value,true)
 p.upNext=[{id:'b'}];assert.equal(f.sidebarBothEmpty.value,false)
 f.sidebarView.value='queue';await f.run();assert.equal(f.sidebarTarget.value,null)
 p.upNext=[];f.rightbarDesktop.value=false;await f.run();assert.equal(f.sidebarTarget.value,null)
 f.rightbarDesktop.value=true;f.rightVisible.value=false;await f.run();assert.equal(f.sidebarTarget.value,null)
 f.rightVisible.value=true;f.wide.value=true;await f.run();assert.equal(f.sidebarTarget.value,null)
 f.wide.value=false;p.current=null;await f.run();assert.equal(f.sidebarBothEmpty.value,true)
 f.state.dispose()
 assert.match(sidebar,/<SyncedLyricLines v-if="lines.length" compact/);assert.match(sidebar,/@update:follow="emit\('update:follow',\$event\)"/)
 assert.match(root,/<PlaybackSidebar v-if="!wide&&rightVisible&&rightbarDesktop"/);assert.match(app,/<aside class="rightbar"[^>]*>[\s\S]*<SidebarLyrics v-if="sidebarView==='lyrics'"/)
 assert.match(app,/<div v-else class="right-queue-scroll"/)
})
test('signal card waits for confirmed lyric absence, rejects late/error results and reacts to an override',async()=>{
 let finish;const p={current:{id:'old'},upNext:[],position:0,seek(){}}
 const workspace={lyrics:id=>id==='old'?new Promise(r=>finish=r):id==='error'?Promise.reject(Error('offline')):Promise.resolve({lines:[]})}
 const f=sidebarFixture({workspace,p});const old=f.run();assert.equal(f.sidebarBothEmpty.value,false)
 p.current={id:'new'};await f.run();assert.equal(f.sidebarBothEmpty.value,true)
 finish({lines:[{time_ms:0,text:'late'}]});await old;assert.equal(f.sidebarBothEmpty.value,true)
 f.state.session.override.value={id:'new',data:{lines:[{time_ms:0,text:'override'}]}};await f.run();assert.equal(f.sidebarBothEmpty.value,false)
 f.state.session.override.value=null;p.current={id:'error'};await f.run();assert.equal(f.sidebarBothEmpty.value,false)
 f.state.dispose()
})

test('a pending read after collapse or disposal cannot restore stale lyrics',async()=>{
 let finish;const pending=new Promise(r=>finish=r)
 const f=offsetFixture({lyrics:()=>pending})
 const first=f.load();f.target.value=null;f.resetLyrics();finish({lines:[{time_ms:1000,text:'old'}],offset_ms:500});await first
 assert.deepEqual(f.lyrics.value.lines,[]);assert.equal(f.loadedLyricId.value,null)
 let late;const g=offsetFixture({lyrics:()=>new Promise(r=>late=r)});const reading=g.load();g.dispose();late({lines:[{time_ms:0,text:'stale'}],offset_ms:500});await reading;assert.deepEqual(g.lyrics.value.lines,[])
})
test('sidebar shares active time, offset seek, rendering and scroll behavior with the full view',async()=>{
 const f=offsetFixture({lyrics:async()=>({lines:[{time_ms:1000,text:'a'},{time_ms:2000,text:'b'}],offset_ms:-250})})
 await f.load();f.p.position=1.24;assert.equal(f.active.value,-1);f.p.position=1.25;assert.equal(f.active.value,0);f.p.position=2.25;assert.equal(f.active.value,1)
 const seeks=[];f.p.seek=v=>seeks.push(v);f.follow.value=false;f.seekLine({time_ms:1000});assert.deepEqual(seeks,[1.25]);assert.equal(f.follow.value,true)
 assert.equal((source.match(/<SyncedLyricLines /g)||[]).length,2);assert.match(sidebarState,/useSyncedLyrics\(/);assert.match(source,/useSyncedLyrics\(/)
 assert.match(linesComponent,/scrollActiveLyric\(scroller.value,props.follow,props.active,props.compact\)/);assert.match(linesComponent,/font-size:14px/);assert.match(linesComponent,/font-size:13px/)
})

test('compact follows the vertical midpoint without altering the full view anchor',()=>{
 const f=fixture();f.scroll(true);assert.deepEqual(f.calls,[['lines',{top:305,behavior:'auto'}]])
 f.follow.value=false;f.scroll(true);assert.equal(f.calls.length,1)
 assert.match(linesComponent,/flex:1;height:0;min-height:0/);assert.match(linesComponent,/text-align:center/);assert.doesNotMatch(linesComponent,/box-shadow:inset|background:color-mix|border:1px solid/)
})


test('sidebar uses the same fixed identity for both views and preserves bilingual spacing',()=>{
 const panel=app.slice(app.indexOf('<aside class="rightbar"'),app.indexOf('</aside>',app.indexOf('<aside class="rightbar"')))
 assert.equal((panel.match(/class="right-cover"/g)||[]).length,1)
 assert.match(panel,/<div class="right-identity">[\s\S]*<div class="right-lower">/)
 assert.doesNotMatch(panel,/right-tabs|miniLyricsExpanded|slice\(0,5\)/);assert.match(panel,/<RouterLink v-if="sidebarBothEmpty" class="right-quality" to="\/signal"/);assert.match(panel,/class="right-empty-state muted small"/)
 assert.match(panel,/:icon="MicVocal"[\s\S]*@click="sidebarView='lyrics'"/)
 assert.match(panel,/:icon="ListMusic"[\s\S]*@click="sidebarView='queue'"/)
 assert.match(panel,/v-for="\(t,i\) in p.upNext"[\s\S]*@click="p.playQueueItem\(p.upNextIndices\[i\]\)"/)
 assert.match(css,/\.live-app \.rightbar\{display:flex;[^}]*overflow:hidden/)
 assert.match(css,/\.live-app \.right-queue-scroll\{[^}]*overflow:auto/)
 assert.match(linesComponent,/\.compact-lyrics\.live-lyrics\{[^}]*gap:9\.6px/)
 assert.match(linesComponent,/\.compact-lyrics\.live-lyrics \.lyric-line\{padding:6px 4px/)
 assert.match(linesComponent,/\.compact-lyrics \.lyric-line small,[^}]*margin-top:2\.3px/)
 assert.match(linesComponent,/resizeObserver.observe\(scroller.value\)/)
 assert.match(linesComponent,/onBeforeUnmount\(\(\)=>resizeObserver\?\.disconnect\(\)\)/)
})


test('sidebar defaults to Up Next and places the queue icon first',()=>{
 const init=sidebarState.match(/const sidebarView=ref\('([^']+)'\)/)
 assert.equal(init?.[1],'queue')
 const group=app.match(/<div class="right-view-switch"[^>]*>([\s\S]*?)<\/div>/)?.[1]
 assert.ok(group)
 assert.deepEqual([...group.matchAll(/<IconButton :icon="(\w+)"[^>]*@click="sidebarView='(\w+)'"\/>/g)].map(m=>m.slice(1)),[['ListMusic','queue'],['MicVocal','lyrics']])
 assert.match(app,/<SidebarLyrics v-if="sidebarView==='lyrics'"[^>]*\/>\s*<div v-else class="right-queue-scroll"/)
 assert.match(source,/if\(mode.value==='lyrics'\)await loadLyrics\(id\)/)
})

test('sidebar scroll viewport uses the space left by the removed status row',()=>{
 const panel=app.slice(app.indexOf('<aside class="rightbar"'),app.indexOf('</aside>',app.indexOf('<aside class="rightbar"')))
 assert.doesNotMatch(panel,/Ready|right-status|sidebar-status/)
 assert.match(css,/\.live-app \.rightbar\{display:flex;[^}]*padding-bottom:0\}/)
 assert.doesNotMatch(css,/@media \(max-height:450px\)\{\.live-app \.rightbar\{[^}]*padding-bottom/)
})


test('double-empty signal card is the first lower-pane child and never changes cover size',()=>{
 const panel=app.slice(app.indexOf('<aside class="rightbar"'),app.indexOf('</aside>',app.indexOf('<aside class="rightbar"')))
 assert.match(panel,/<div class="right-lower">\s*<RouterLink v-if="sidebarBothEmpty" class="right-quality"[^>]*>[\s\S]*?<\/RouterLink>\s*<div class="right-title queue-head right-view-head">/)
 assert.doesNotMatch(css,/\.rightbar\.both-empty \.right-identity/)
 assert.match(css,/\.rightbar\.both-empty \.right-lower\{[^}]*overflow:auto/)
 assert.match(css,/\.rightbar\.both-empty \.right-quality\{flex:none;/)
})

test('right pane drag preserves divider height across compact layout and reverses continuously',()=>{
 const ref=value=>({value}),code=sidebarState.slice(sidebarState.indexOf('const rightPane=ref(null)'),sidebarState.indexOf("const sidebarView=ref('queue')"))
 const s=new Function('ref','getComputedStyle',code+'\nreturn {rightPane,paneHeight,compactAt,startPaneResize,movePaneResize,stopPaneResize,keyPaneResize}')(ref,()=>({paddingTop:'20px',paddingBottom:'0px'}))
 const height=()=>s.paneHeight.value??350,cover={getBoundingClientRect:()=>({height:s.paneHeight.value!==null&&height()<=s.compactAt.value?64:height()-60})}
 const identity={clientWidth:290,getBoundingClientRect:()=>({height:height()}),querySelector:()=>cover}
 s.rightPane.value={clientHeight:800,querySelector:()=>identity}
 let capture;const e={button:0,pointerId:1,clientY:400,currentTarget:{setPointerCapture:id=>capture=id}}
 s.startPaneResize(e);assert.equal(capture,1);assert.equal(s.compactAt.value,130);s.movePaneResize({...e,pointerId:2,clientY:250});assert.equal(s.paneHeight.value,null)
 for(let d=1;d<=286;d++){s.movePaneResize({...e,clientY:400-d});assert.equal(s.paneHeight.value,350-d)}
 s.movePaneResize({...e,clientY:0});assert.equal(s.paneHeight.value,64)
 s.stopPaneResize(e);s.startPaneResize({...e,clientY:114});s.movePaneResize({...e,clientY:115});assert.equal(s.paneHeight.value,65);assert.equal(s.compactAt.value,130)
 for(let d=285;d>0;d--){s.movePaneResize({...e,clientY:400-d});assert.equal(s.paneHeight.value,350-d)}
 s.movePaneResize(e);assert.equal(s.paneHeight.value,null);s.stopPaneResize(e);s.movePaneResize({...e,clientY:0});assert.equal(s.paneHeight.value,null)
 s.keyPaneResize({key:'Home',preventDefault(){}});assert.equal(s.paneHeight.value,64);s.keyPaneResize({key:'ArrowDown',preventDefault(){}});assert.equal(s.paneHeight.value,80);s.keyPaneResize({key:'End',preventDefault(){}});assert.equal(s.paneHeight.value,null)
 assert.doesNotMatch(code,/localStorage|sessionStorage|browserStorage/);assert.match(app,/class="right-pane-splitter"[^>]*@lostpointercapture="stopPaneResize"/);assert.match(css,/var\(--right-identity-height\)/);assert.doesNotMatch(css,/right-pane-splitter::after/)
 assert.match(css,/\.rightbar\.compact-identity \.right-identity\{flex-direction:row;align-items:center;gap:10px\}/);assert.match(css,/@container \(max-height:440px\)\{[\s\S]*?flex-direction:row/);assert.match(css,/@container \(max-height:230px\)/)
 assert.match(app,/<QueueSummary :remaining=/);assert.match(source,/<PlaybackQueuePanel /);assert.match(readFileSync(new URL('../frontend/src/features/playback/components/PlaybackQueuePanel.vue',import.meta.url),'utf8'),/<QueueSummary :remaining=/)
})

test('sidebar-only lyric spacing and inactive opacity preserve the full lyrics layout',()=>{
 const styles=linesComponent.split('<style scoped>')[1].split('</style>')[0]
 assert.match(sidebar,/<SyncedLyricLines v-if="lines.length" compact /)
 for(const tag of source.matchAll(/<SyncedLyricLines\b[^>]*>/g))assert.doesNotMatch(tag[0],/\bcompact\b/)
 assert.match(styles,/\.compact-lyrics\.live-lyrics\{[^}]*gap:9\.6px;/)
 assert.match(styles,/\.compact-lyrics\.live-lyrics \.lyric-line\{[^}]*padding:6px 4px;[^}]*opacity:1;/)
 assert.match(styles,/\.compact-lyrics \.lyric-line small,\.compact-lyrics \.lyric-line\.current small\{[^}]*margin-top:2\.3px;/)
 assert.match(styles,/\.compact-lyrics\.live-lyrics \.lyric-line:not\(\.current\)\{opacity:\.65\}/)
})


test('lyrics session follows playback actions and provider availability without Player Store state',()=>{
 let action,unsubscribed=false,watcher,dispose,available=true
 const player={queue:[{id:'a'},{id:'b'}],index:0,$onAction:fn=>{action=fn;return ()=>unsubscribed=true}}
 const create=new Function('ref','watch','onScopeDispose',shared.replace(/^import[^\n]*\n/m,'').replaceAll('export function','function').replace('export const lyricSessionKey','const lyricSessionKey')+'\nreturn createLyricSession')(ref,(get,fn)=>watcher=()=>fn(get()),fn=>dispose=fn)
 const state=create(player,()=>available),value={id:'a',data:{lines:[]},owner:'provider'}
 state.override.value=value;action({name:'select',args:[0]});assert.equal(state.override.value,value)
 action({name:'remove',args:[1]});assert.equal(state.override.value,value)
 action({name:'select',args:[1]});assert.equal(state.override.value,null)
 state.override.value=value;action({name:'remove',args:[0]});assert.equal(state.override.value,null)
 state.override.value=value;action({name:'reset',args:[]});assert.equal(state.override.value,null)
 state.override.value=value;available=false;watcher();assert.equal(state.override.value,null)
 dispose();assert.ok(unsubscribed)
 const store=readFileSync(new URL('../frontend/src/features/playback/player.js',import.meta.url),'utf8');assert.doesNotMatch(store,/lyricOverride|lyricSession/)
})

test('returning lyrics read waits for a later adjustment queued during an earlier write',async()=>{
 const calls=[],gates=[];let stored=0
 const api=async(path,method,body)=>{calls.push([path,method,body?.offset_ms]);if(method==='PUT'){await new Promise(resolve=>gates.push(resolve));stored=body.offset_ms}return {offset_ms:stored}}
 const first=saveOnlineLyricOffset('returning-track',250,api);await new Promise(r=>setTimeout(r,0));const read=readOnlineLyrics('returning-track',api);const last=saveOnlineLyricOffset('returning-track',750,api)
 gates[0]();await first;await new Promise(r=>setTimeout(r,0));assert.deepEqual(calls.map(c=>c[1]),['PUT','PUT']);gates[1]();await last;assert.deepEqual(await read,{offset_ms:750});assert.deepEqual(calls.map(c=>c[1]),['PUT','PUT',undefined])
})

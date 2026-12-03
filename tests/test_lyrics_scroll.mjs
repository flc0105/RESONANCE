import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import test from 'node:test'
const source=readFileSync(new URL('../frontend/src/views/PlaybackView.vue',import.meta.url),'utf8')
const css=readFileSync(new URL('../frontend/src/runtime.css',import.meta.url),'utf8')
const shared=readFileSync(new URL('../frontend/src/synced-lyrics.js',import.meta.url),'utf8')
const linesComponent=readFileSync(new URL('../frontend/src/components/SyncedLyricLines.vue',import.meta.url),'utf8')
const sidebar=readFileSync(new URL('../frontend/src/components/SidebarLyrics.vue',import.meta.url),'utf8')
const app=readFileSync(new URL('../frontend/src/App.vue',import.meta.url),'utf8')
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
 const tools=readFileSync(new URL('../frontend/src/components/LyricTools.vue',import.meta.url),'utf8')
 assert.match(extra,/@media\(max-width:740px\)\{/)
 assert.match(extra,/padding:5px 0 66px!important/)
 assert.match(extra,/\.lyrics-stage\{[^}]*overflow:hidden/)
 assert.match(extra,/\.lyric-left\{[^}]*flex:none/)
 assert.match(extra,/\.live-lyrics\{[^}]*overflow:auto/)
 assert.match(tools,/@media\(max-width:740px\)\{[\s\S]*\.lyric-toolbar\.floating\{position:absolute;/)
 assert.match(tools,/backdrop-filter:var\(--media-glass-filter\)/);assert.match(readFileSync(new URL('../frontend/src/ui.css',import.meta.url),'utf8'),/--media-glass-filter:blur\(10px\)/)
 assert.doesNotMatch(source,/toolsExpanded|lyric-tools-collapse|lyric-tools-expand/)
 assert.match(linesComponent,/watch\(\(\)=>props.translation,\(\)=>\{if\(props.mobile\|\|props.compact\)nextTick\(scroll\)\}\)/)
})

// Exercise the actual shared view handlers and ordered online resource writes.
import {readOnlineLyrics,saveOnlineLyricOffset} from '../frontend/src/lyrics-resource.js'
const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
function sharedFixture({workspace,target,player,isCurrent,onError,api}){
 let dispose
 const useSyncedLyrics=new Function('ref','computed','onScopeDispose',shared.replace(/^import[^\n]*\n/m,'').replaceAll('export function','function')+'\nreturn useSyncedLyrics')(ref,computed,fn=>dispose=fn)
 return {...useSyncedLyrics({workspace,target,player,isCurrent,onError,api}),dispose:()=>dispose()}
}
function offsetFixture(workspace){
 const target=ref('a'),errors=[],p={lyricOverride:null,position:0,seek:()=>{}}
 const api=()=>assert.fail('unexpected network')
 const state=sharedFixture({target,isCurrent:ref(true),player:p,workspace,api,onError:e=>errors.push(e.message)})
 return {...state,target,p,errors,load(){state.resetLyrics();return state.loadLyrics(target.value)}}
}
test('stored adjustment restores per track, preserves lyric replacement and resets to zero',async()=>{
 const stored={a:500,b:-250},calls=[]
 const f=offsetFixture({lyrics:async id=>({lines:[{time_ms:1000,text:id}],offset_ms:stored[id]||0}),saveLyricOffset:async(id,ms)=>{calls.push([id,ms]);stored[id]=ms}})
 await f.load();assert.equal(f.offset.value,.5)
 f.adjustOffset(.25);f.adjustOffset(.25);assert.equal(f.offset.value,1);assert.deepEqual(calls,[['a',750],['a',1000]])
 f.applyOnlineLyrics({lines:[{time_ms:500,text:'temporary'}],offset_ms:500});assert.equal(f.offset.value,1)
 f.adjustOffset(-.25);await f.load();assert.equal(f.offset.value,.75);assert.equal(f.lyrics.value.lines[0].text,'temporary')
 f.target.value='b';await f.load();assert.equal(f.offset.value,-.25);f.adjustOffset(.25);assert.equal(stored.b,0)
 f.p.lyricOverride=null;f.target.value='a';await f.load();assert.equal(f.offset.value,.75)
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

// The actual sidebar setup uses an inert null target when collapsed, not a hidden live list.
test('collapsed sidebar neither loads lyrics nor reads position; reopening loads current track',async()=>{
 const props={expanded:true},calls=[],seeks=[];let pos=0,positionReads=0,watchHandler,state
 const p={current:{id:'a'},lyricOverride:null,get position(){positionReads++;return pos},seek:v=>seeks.push(v)}
 const workspace={lyrics:async id=>{calls.push(id);return {offset_ms:500,lines:[{time_ms:1000,text:id},{time_ms:2000,text:'next'}]}}}
 const setup=sidebar.slice(sidebar.indexOf('const target='),sidebar.indexOf('</script>'))
 const useSyncedLyrics=args=>{state=sharedFixture(args);return state}
 const watch=(source,fn)=>watchHandler=()=>fn(source.value)
 const result=new Function('computed','watch','props','p','workspace','api','useSyncedLyrics',setup+'\nreturn {target,hasLines,active,follow,seekLine}')(computed,watch,props,p,workspace,()=>{},useSyncedLyrics)
 await watchHandler();assert.deepEqual(calls,['a']);assert.equal(result.hasLines.value,true)
 pos=1.5;assert.equal(result.active.value,1);result.seekLine({time_ms:1000});assert.deepEqual(seeks,[.5])
 props.expanded=false;await watchHandler();const reads=positionReads
 p.current={id:'b'};await watchHandler();pos=2;assert.equal(result.active.value,-1);assert.equal(positionReads,reads);assert.deepEqual(calls,['a']);assert.equal(result.hasLines.value,false)
 props.expanded=true;await watchHandler();assert.deepEqual(calls,['a','b']);assert.equal(state.lyrics.value.lines[0].text,'b');assert.equal(result.active.value,1)
 assert.match(sidebar,/<SyncedLyricLines v-if="hasLines" compact/);assert.match(sidebar,/:aria-expanded="expanded"/)
 assert.match(app,/<aside class="rightbar" v-if="!wide&&rightVisible">[\s\S]*<SidebarLyrics v-if="rightbarDesktop&&p.current" v-model:expanded="miniLyricsExpanded"\/>/)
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
 assert.equal((source.match(/<SyncedLyricLines /g)||[]).length,2);assert.match(sidebar,/useSyncedLyrics\(/);assert.match(source,/useSyncedLyrics\(/)
 assert.match(linesComponent,/scrollActiveLyric\(scroller.value,props.follow,props.active,props.compact\)/);assert.match(linesComponent,/font-size:14px/);assert.match(linesComponent,/font-size:13px/)
})

test('compact follows the vertical midpoint without altering the full view anchor',()=>{
 const f=fixture();f.scroll(true);assert.deepEqual(f.calls,[['lines',{top:305,behavior:'auto'}]])
 f.follow.value=false;f.scroll(true);assert.equal(f.calls.length,1)
 assert.match(linesComponent,/height:260px/);assert.match(linesComponent,/text-align:center/);assert.doesNotMatch(linesComponent,/box-shadow:inset|background:color-mix|border:1px solid/)
})


test('sidebar collapse tightens only its following divider and bilingual groups gain 20 percent spacing',()=>{
 assert.match(sidebar,/<section class="sidebar-lyrics" :class="\{'is-collapsed':!expanded\}"/);
 assert.match(css,/\.sidebar-lyrics\.is-collapsed \+ \.right-divider\{margin-top:8px\}/);
 assert.match(app,/<SidebarLyrics[^>]*\/><div class="right-divider"\/>/);
 assert.match(linesComponent,/\.compact-lyrics\.live-lyrics\{[^}]*gap:8px/);
 assert.match(linesComponent,/\.compact-lyrics\.live-lyrics \.lyric-line\{padding:5px 4px/);
 assert.match(linesComponent,/\.compact-lyrics \.lyric-line small,[^}]*margin-top:2px/);
})

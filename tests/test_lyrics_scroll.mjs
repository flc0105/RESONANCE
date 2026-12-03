import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import test from 'node:test'
const source=readFileSync(new URL('../frontend/src/views/PlaybackView.vue',import.meta.url),'utf8')
const css=readFileSync(new URL('../frontend/src/runtime.css',import.meta.url),'utf8')
const functions=source.slice(source.indexOf('function scroll(){'),source.indexOf('watch([active,follow,lyrics]'))
function fixture(){
 const calls=[]
 const scroller={value:{scrollTop:30,clientHeight:300,getBoundingClientRect:()=>({top:200}),scrollTo:o=>calls.push(['lines',o]),querySelector:()=>({getBoundingClientRect:()=>({top:600})})}}
 const follow={value:true},active={value:10}
 const scroll=new Function('matchMedia','scroller','follow','active',functions+'\nreturn scroll')(()=>({matches:true}),scroller,follow,active)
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
 assert.match(mobile,/<div class="lyric-left">[\s\S]*<div class="lyric-right"><div ref="scroller" class="lyric-lines live-lyrics" @wheel.passive="follow=false" @touchmove.passive="follow=false"/)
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
 assert.match(source,/watch\(translation,\(\)=>\{if\(isMobileLyrics.value\)nextTick\(scroll\)\}\)/)
})

// Exercise the actual shared view handlers and ordered online resource writes.
import {readOnlineLyrics,saveOnlineLyricOffset} from '../frontend/src/lyrics-resource.js'
const offsetHandlers=source.slice(source.indexOf('function showLyrics('),source.indexOf('function playInspected('))
function offsetFixture(workspace){
 const ref=value=>({value}),target=ref('a'),mode=ref('lyrics'),explicit=ref(false),details=ref(null),lyrics=ref({lines:[]}),err=ref(''),offset=ref(0),loadedLyricId=ref(null),follow=ref(true),errors=[],p={lyricOverride:null},l={fail:e=>errors.push(e.message)}
 const api=()=>assert.fail('unexpected network')
 const args={target,mode,explicit,details,lyrics,err,offset,loadedLyricId,follow,p,l,api,workspace}
 return {...args,errors,...new Function(...Object.keys(args),'let serial=0;\n'+offsetHandlers+'\nreturn {load,adjustOffset,applyOnlineLyrics}')(...Object.values(args))}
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

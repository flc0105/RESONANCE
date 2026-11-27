import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import test from 'node:test'
const source=readFileSync(new URL('../frontend/src/views/PlaybackView.vue',import.meta.url),'utf8')
const css=readFileSync(new URL('../frontend/src/runtime.css',import.meta.url),'utf8')
const functions=source.slice(source.indexOf('function mobileLyrics(){'),source.indexOf('watch([active,follow,lyrics]'))
function fixture(mobile){
 const calls=[]
 const lyricViewport={value:{scrollTop:100,clientHeight:400,getBoundingClientRect:()=>({top:150}),scrollTo:o=>calls.push(['viewport',o])}}
 const scroller={value:{scrollTop:30,clientHeight:300,getBoundingClientRect:()=>({top:200}),scrollTo:o=>calls.push(['lines',o]),querySelector:()=>({getBoundingClientRect:()=>({top:600})})}}
 const follow={value:true},active={value:10},mode={value:'lyrics'},isMobileLyrics={value:mobile}
 const run=new Function('matchMedia','lyricViewport','scroller','follow','active','mode','isMobileLyrics',functions+'\nreturn {scroll,pauseLyricFollow}')
 return {calls,follow,active,...run(()=>({matches:true}),lyricViewport,scroller,follow,active,mode,isMobileLyrics)}
}
test('mobile follows in content viewport; manual scroll pauses following',()=>{
 const f=fixture(true);f.scroll();assert.deepEqual(f.calls,[['viewport',{top:410,behavior:'auto'}]])
 f.pauseLyricFollow();assert.equal(f.follow.value,false);f.scroll();assert.equal(f.calls.length,1)
 f.follow.value=true;f.scroll();assert.equal(f.calls.length,2)
})
test('desktop retains independent lyric scroller',()=>{
 const f=fixture(false);f.pauseLyricFollow();assert.equal(f.follow.value,true);f.scroll();assert.deepEqual(f.calls,[['lines',{top:325,behavior:'auto'}]])
 f.active.value=-1;f.scroll();assert.equal(f.calls.length,1)
})
test('mobile and desktop render separate layouts',()=>{
 const mobile=source.slice(source.indexOf('<div v-if="isMobileLyrics" class="lyrics-workspace">'),source.indexOf('<div v-else class="lyrics-stage">'))
 const desktop=source.slice(source.indexOf('<div v-else class="lyrics-stage">'),source.indexOf('</template><template v-else-if="mode===\'info\'&&t">'))
 assert.match(mobile,/<TrackCollectionActions :track="t" compact\/>/)
 assert.match(mobile,/<div v-show="toolsExpanded" class="lyric-tools"/)
 assert.match(mobile,/<button v-if="!toolsExpanded"[^>]+lyric-tools-expand/)
 assert.match(desktop,/<TrackCollectionActions :track="t"\/>/)
 assert.match(desktop,/<UiCheckbox class="lyric-translation" v-model="translation">译文/)
 assert.match(desktop,/class="lyric-header"/);assert.match(desktop,/class="lyric-footer"/)
 assert.doesNotMatch(desktop,/lyric-tools|compact/)
 assert.match(source,/isMobileLyrics.value=event.matches/)
})
test('collapsed disclosure is out of flow and mobile CSS does not affect desktop',()=>{
 const extra=css.split('/* Mobile-only lyric workspace;')[1]
 assert.match(extra,/@media\(max-width:740px\)\{/)
 assert.match(extra,/\.lyric-tools-expand\{position:absolute;/)
 assert.doesNotMatch(extra,/is-collapsed/)
 assert.match(source,/@click="toolsExpanded=false"/);assert.match(source,/@click="toolsExpanded=true"/)
 assert.match(source,/watch\(toolsExpanded,\(\)=>\{if\(isMobileLyrics.value\)nextTick\(scroll\)\}\)/)
})

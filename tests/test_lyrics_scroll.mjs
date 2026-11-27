import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import test from 'node:test'

// Exercise the actual component's scroll functions without browser or Vue dependencies.
const source=readFileSync(new URL('../frontend/src/views/PlaybackView.vue',import.meta.url),'utf8')
const functions=source.slice(source.indexOf('function mobileLyrics(){'),source.indexOf('watch([active,follow,lyrics,translation]'))
function fixture(mobile){
 const calls=[]
 const lyricViewport={value:{scrollTop:100,clientHeight:400,getBoundingClientRect:()=>({top:150}),scrollTo:o=>calls.push(['viewport',o])}}
 const scroller={value:{scrollTop:30,clientHeight:300,getBoundingClientRect:()=>({top:200}),scrollTo:o=>calls.push(['lines',o]),querySelector:()=>({getBoundingClientRect:()=>({top:600})})}}
 const follow={value:true},active={value:10},mode={value:'lyrics'}
 const media=q=>({matches:q.includes('740px')?mobile:true})
 const run=new Function('matchMedia','lyricViewport','scroller','follow','active','mode',functions+'\nreturn {scroll,pauseLyricFollow}')
 return {calls,follow,active,...run(media,lyricViewport,scroller,follow,active,mode)}
}
test('mobile follows active line by scrolling the content viewport',()=>{
 const f=fixture(true);f.scroll();assert.deepEqual(f.calls,[['viewport',{top:410,behavior:'auto'}]])
 f.pauseLyricFollow();assert.equal(f.follow.value,false);f.scroll();assert.equal(f.calls.length,1)
 f.follow.value=true;f.scroll();assert.equal(f.calls.length,2)
})
test('desktop keeps its lyric scroller and ignores panel-level pause',()=>{
 const f=fixture(false);f.pauseLyricFollow();assert.equal(f.follow.value,true);f.scroll();assert.deepEqual(f.calls,[['lines',{top:325,behavior:'auto'}]])
 f.active.value=-1;f.scroll();assert.equal(f.calls.length,1)
})

test('toolbar is outside the scroll viewport and uses explicit toggle controls',()=>{
 const workspace=source.slice(source.indexOf('<div class="lyrics-workspace">'),source.indexOf('</template>',source.indexOf('<div class="lyrics-workspace">')))
 assert.match(workspace,/<\/div>\s*<div class="lyric-tools"[^>]*role="toolbar"/)
 assert.match(workspace,/@click="offset-=\.25"/)
 assert.match(workspace,/@click="offset\+=\.25"/)
 assert.match(workspace,/:aria-pressed="translation"/)
 assert.match(workspace,/:aria-pressed="follow"/)
 assert.match(workspace,/<TrackCollectionActions :track="t" compact\/>/)
 assert.doesNotMatch(workspace,/<UiCheckbox/)
})

test('collapsing the toolbar hides controls but leaves disclosure accessible',()=>{
 assert.match(source,/toolsExpanded=ref\(true\)/)
 assert.match(source,/<div v-show="toolsExpanded" class="lyric-tools-actions">/)
 assert.match(source,/<div v-show="toolsExpanded" class="lyric-offset-group"/)
 assert.match(source,/:aria-expanded="toolsExpanded"/)
 assert.match(source,/@click="toolsExpanded=!toolsExpanded"/)
 assert.match(source,/watch\(toolsExpanded,\(\)=>nextTick\(scroll\)\)/)
})

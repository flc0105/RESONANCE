import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import test from 'node:test'
const source=readFileSync(new URL('../../../frontend/src/features/playback/PlaybackView.vue',import.meta.url),'utf8')
const panel=readFileSync(new URL('../../../frontend/src/features/playback/components/NowPlayingPanel.vue',import.meta.url),'utf8')
const code=source.slice(source.indexOf('const artistCover=ref('),source.indexOf('async function load('))
function fixture(api,offline=false){
 const ref=value=>({value}),target=ref('a'),mode=ref('now-playing');let handler,cleanup
 const watch=(sources,fn)=>{handler=fn}
 const state=new Function('ref','watch','target','mode','offline','api',code+'\nreturn {artistCover,showArtistCover,toggleArtistCover}') (ref,watch,target,mode,offline,api)
 return {...state,update(id,view='now-playing'){cleanup?.();cleanup=null;target.value=id;mode.value=view;return handler([id,view],null,fn=>cleanup=fn)}}
}
test('custom avatar toggles locally and new tracks reset to album cover',async()=>{
 const calls=[];const f=fixture(async path=>{calls.push(path);return {cover:path.includes('/a/')?'artist-key':null}})
 await f.update('a');assert.equal(f.artistCover.value,'artist-key');assert.equal(f.showArtistCover.value,false)
 f.toggleArtistCover();assert.equal(f.showArtistCover.value,true);f.toggleArtistCover();assert.equal(f.showArtistCover.value,false)
 f.toggleArtistCover();await f.update('b');assert.equal(f.artistCover.value,null);assert.equal(f.showArtistCover.value,false)
 f.toggleArtistCover();assert.equal(f.showArtistCover.value,false);assert.deepEqual(calls,['/tracks/a/artist-cover','/tracks/b/artist-cover'])
})
test('stale responses, lyrics, errors and offline cannot enable the toggle',async()=>{
 let resolve;let signal;const calls=[]
 const f=fixture((path,method,body,s)=>{calls.push(path);if(path.includes('/a/')){signal=s;return new Promise(r=>resolve=r)}throw Error('unavailable')})
 const old=f.update('a');await f.update('b');assert.equal(signal.aborted,true);resolve({cover:'artist-stale'});await old;assert.equal(f.artistCover.value,null)
 await f.update('a','lyrics');assert.equal(calls.length,2);f.toggleArtistCover();assert.equal(f.showArtistCover.value,false)
 const offline=fixture(()=>assert.fail('offline request'),true);await offline.update('a');assert.equal(offline.artistCover.value,null)
})
test('only the cover page renders a button for a custom avatar',()=>{
 assert.match(panel,/<button v-if="artistCover"[^>]+@click="emit\('toggle-cover'\)"/);assert.match(source,/<NowPlayingPanel[^>]*@toggle-cover="toggleArtistCover"/)
 assert.match(panel,/<Cover v-else class="now-cover" :cover="t\?\.cover"\/>/)
 const lyrics=source.slice(source.indexOf('<template v-else-if="mode===\'lyrics\'&&t">'))
 assert.doesNotMatch(lyrics.split('</template><template v-else-if="mode===\'info\'&&t">')[0],/toggleArtistCover|artistCover/)
})

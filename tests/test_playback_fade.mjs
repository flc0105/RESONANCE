import test from 'node:test'
import assert from 'node:assert/strict'
import {createPlaybackFade,FADE_MS} from '../frontend/src/playback-fade.js'
import {playbackNotice} from '../frontend/src/playback-notice.js'
import {readFile} from 'node:fs/promises'
function fixture(audio={volume:1}){
 let now=0,id=0;const jobs=new Map()
 const fade=createPlaybackFade(audio,{now:()=>now,schedule:fn=>{jobs.set(++id,fn);return id},unschedule:id=>jobs.delete(id)})
 function advance(ms){now+=ms;const batch=[...jobs];jobs.clear();for(const [,fn] of batch)fn()}
 return {fade,audio,advance,jobs}
}
test('gain envelope multiplies the user volume and ends exactly at zero or base volume',async()=>{
 const {fade,audio,advance}=fixture();fade.setVolume(.8);const out=fade.to(0,FADE_MS.pause);advance(75);assert.ok(Math.abs(audio.volume-.4)<1e-8);fade.setVolume(.5);assert.equal(audio.volume,.25);advance(75);assert.equal(await out,true);assert.equal(audio.volume,0);const enter=fade.to(1,200);advance(200);assert.equal(await enter,true);assert.equal(audio.volume,.5)
})
test('cancellation invalidates stale pause and resets volume',async()=>{
 const {fade,audio,advance,jobs}=fixture();fade.setVolume(.7);const old=fade.to(0,120);advance(50);fade.cancel();assert.equal(await old,false);advance(500);assert.equal(audio.volume,.7);assert.equal(jobs.size,0)
})
test('ignored volume writes degrade safely without hanging',async()=>{
 const {fade,advance}=fixture({get volume(){return 1},set volume(v){}});const out=fade.to(0,150);advance(16);assert.equal(await out,true);assert.equal(fade.gain,1)
})
test('offline notice distinguishes missing resource, generic error, and normal offline-download mode',async()=>{
 assert.equal(playbackNotice(),null);assert.equal(playbackNotice({error:'File or directory unavailable'}).unavailable,true);assert.equal(playbackNotice({code:'resource_unavailable'}).unavailable,true);assert.equal(playbackNotice({unavailable:true,local:true}),null);assert.equal(playbackNotice({error:'Permission denied'}).unavailable,false)
 const view=await readFile(new URL('../frontend/src/views/PlaybackView.vue',import.meta.url),'utf8'),css=await readFile(new URL('../frontend/src/runtime.css',import.meta.url),'utf8');assert.match(view,/class="playback-resource-notice"[\s\S]*?<div ref="panel"/);assert.doesNotMatch(view,/class="notice error-text playback-error"/);assert.equal((view.match(/:empty-text="lyricEmptyText"/g)||[]).length,2);assert.match(css,/has-resource-notice\{grid-template-rows:auto auto minmax\(0,1fr\)/)
})

// Exercise the actual store action code with a controlled media element/API.
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import * as quality from '../frontend/src/stream-quality.js'
import {ListeningSession} from '../frontend/src/listening.js'
import {playbackPersistence} from '../frontend/src/session-state.js'
import {webcrypto} from 'node:crypto'
const text=(await readFile(new URL('../frontend/src/stores/player.js',import.meta.url),'utf8')).replace(/^import .*\n/gm,'').replace('export const usePlayer=','const usePlayer=')+'\nreturn {usePlayer,audio}'
function setup(){
 let state;const requests=[],gates=new Map();const storage=new Map()
 class FakeAudio extends EventTarget{constructor(){super();this.paused=true;this.currentTime=0;this.duration=120;this.readyState=4;this.networkState=1;this.buffered={length:0};this.playbackRate=1;this.ended=false;this.src=''}pause(){this.paused=true;this.dispatchEvent(new Event('pause'))}play(){this.paused=false;this.dispatchEvent(new Event('playing'));return Promise.resolve()}load(){this.currentTime=0;if(this.src)this.dispatchEvent(new Event('loadedmetadata'))}getAttribute(){return this.src}removeAttribute(){this.src=''}canPlayType(){return 'probably'}}
 const api=async(path,method,body)=>{requests.push({path,body});if(body&&path==='/stream/prepare'){const g=gates.get(body.track_id+':'+body.quality);if(g&&!body.prefetch)await g;return {state:'ready',track_id:body.track_id,quality:body.quality,mode:'direct',source:{size:1000},stream:{mime:'audio/flac',size:1000},url:'/api/stream/'+body.track_id+'?quality='+body.quality}}return {}}
 const defineStore=(_name,opt)=>()=>{if(state)return state;state=opt.state();for(const [name,get] of Object.entries(opt.getters))Object.defineProperty(state,name,{get:()=>get(state)});for(const [name,action] of Object.entries(opt.actions))state[name]=action.bind(state);return state}
 const lib=()=>({recordPlay:async()=>{}});const win={addEventListener(){}};const nav={};const local={getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}
 if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:webcrypto})
 const {usePlayer,audio}=new Function('defineStore','markRaw','useLibrary','ListeningSession','api','qualityOptions','defaultStreaming','nextIndex','Audio','localStorage','navigator','window','setInterval','watch','document','browserStorage','playbackPersistence',text)(defineStore,v=>v,lib,ListeningSession,api,quality.qualityOptions,quality.defaultStreaming,quality.nextIndex,FakeAudio,local,nav,win,()=>0,()=>{},win,()=>local,playbackPersistence)
 const p=usePlayer();p.init();return {p,audio,requests,gates}
}
const a={id:'a',duration:120,codec:'FLAC',size:1000},b={id:'b',duration:120,codec:'FLAC',size:1000}
const tick=()=>new Promise(resolve=>setTimeout(resolve,0))
test('switch quality preserves position and paused state',async()=>{const {p,audio}=setup();p.playList([a,b]);await tick();p.seek(42);p.pause();await p.setQuality('aac256');assert.equal(audio.currentTime,42);assert.equal(p.position,42);assert.equal(audio.paused,true);assert.equal(p.resource.quality,'aac256');p.reset()})
test('old asynchronous preparation cannot replace newly selected track',async()=>{const {p,audio,gates}=setup();await p.setQuality('aac256');let release;gates.set('a:aac256',new Promise(r=>release=r));p.playList([a,b]);p.select(1);await tick();release();await tick();assert.equal(p.current.id,'b');assert.equal(p.resource.track_id,'b');assert.match(audio.src,/\/b\?/);p.reset()})
test('next track is prefetched and no original fallback occurs on preparation error',async()=>{const {p,requests,audio,gates}=setup();await p.setQuality('aac256');p.playList([a,b]);await new Promise(r=>setTimeout(r,300));assert.ok(requests.some(x=>x.body?.prefetch&&x.body.track_id==='b'));let reject;gates.set('a:aac128',new Promise((_,r)=>reject=r));const sw=p.setQuality('aac128');reject(new Error('transcode failed'));await sw;assert.equal(audio.src,'');assert.equal(p.resource,null);assert.match(p.error,/transcode failed/);p.reset()})

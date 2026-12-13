import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {readReleaseGrouping,saveReleaseGrouping,groupArtistReleases} from '../frontend/src/features/library/artist-release-groups.js'
import {bindMediaSession,clearMediaSession,browserMediaSnapshot,audioOutput,publishMediaSession} from '../frontend/src/features/playback/browser-media.js'
const src=file=>readFile(new URL('../frontend/src/'+file,import.meta.url),'utf8')

test('product version is read from the single package manifest by both builds',async()=>{
 const manifest=JSON.parse(await readFile(new URL('../frontend/package.json',import.meta.url),'utf8'))
 const lock=JSON.parse(await readFile(new URL('../frontend/package-lock.json',import.meta.url),'utf8'))
 assert.match(manifest.version,/^\d+\.\d+\.\d+$/);assert.equal(lock.version,manifest.version);assert.equal(lock.packages[''].version,manifest.version)
 const nav=await src('app/shell/ShellNavigation.vue')
 assert.match(nav,/import \{version\} from '\.\.\/\.\.\/\.\.\/package\.json'/);assert.match(nav,/<span>v\{\{version\}\}<\/span>/);assert.doesNotMatch(nav,/v0\.1\.\d+/)
 assert.match(await src('features/offline/build.mjs'),/plugins:\[vue\(\)\]/)
})

test('release grouping preference survives remount, unsupported storage and empty groups',()=>{
 const data=new Map(),storage={getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)}
 assert.equal(readReleaseGrouping(storage),false)
 saveReleaseGrouping(storage,true);assert.equal(readReleaseGrouping(storage),true)
 assert.deepEqual(groupArtistReleases([]),[]);assert.equal(groupArtistReleases([{release_type:'Album'},{release_type:'Album'}]).length,1)
 assert.equal(readReleaseGrouping(storage),true);assert.equal(groupArtistReleases([{release_type:'Album'},{release_type:'EP'}]).length,2)
 saveReleaseGrouping(storage,false);assert.equal(readReleaseGrouping(storage),false)
 const denied={getItem(){throw new Error('denied')},setItem(){throw new Error('denied')}}
 assert.equal(readReleaseGrouping(null),false);assert.equal(readReleaseGrouping(denied),false);assert.doesNotThrow(()=>saveReleaseGrouping(denied,true))
})

test('sidebar empty views fill remaining space and large waveform alone loses 10% height',async()=>{
 const css=await src('shared/styles/runtime.css'),seek=await src('features/playback/components/SeekBar.vue')
 assert.match(css,/\.rightbar\.both-empty \.right-lower\{flex:1 1 0;/)
 assert.match(css,/\.rightbar\.both-empty \.right-queue-scroll,\.live-app \.rightbar\.both-empty \.sidebar-lyrics\{flex:1 1 0;min-height:80px;overflow:auto\}/)
 assert.match(css,/\.right-queue-scroll:has\(> \.right-empty-state\)\{display:flex;flex-direction:column\}/)
 assert.match(css,/\.right-empty-state\{display:flex;flex-direction:column;align-items:center;justify-content:center;[^}]*flex:1 0 auto;/)
 assert.doesNotMatch(css,/\.rightbar\.both-empty \.right-empty-state\{height:/)
 assert.match(seek,/\.wave-seek\{[^}]*height:28px/);assert.match(seek,/\.wave-seek-large\{height:61\.2px\}/)
 const view=await src('features/playback/PlaybackView.vue'),now=await src('features/playback/components/NowPlayingPanel.vue')
 assert.match(view,/<NowPlayingPanel[^>]*@toggle-cover="toggleArtistCover" @play="playInspected" @playlist="l.choose\(\[t\]\)"/)
 assert.match(now,/<SeekBar large\/><PlayerControls large\/>/);assert.doesNotMatch(now,/usePlayer\(|useLibrary\(|new Audio\(/)
})

test('browser media-session controls dispatch to the same store and release every handler',()=>{
 const calls=[],handlers=new Map(),positions=[]
 const navigator={mediaSession:{setActionHandler:(action,handler)=>handlers.set(action,handler),setPositionState:value=>positions.push(value)}}
 const store={position:22,resume:()=>calls.push('resume'),pause:()=>calls.push('pause'),next:()=>calls.push('next'),prev:()=>calls.push('prev'),seek:x=>calls.push(x),current:{title:'A',artist:'B',album:'C'},duration:20,playing:true,resource:{id:'r'}}
 bindMediaSession(navigator,store);assert.equal(handlers.size,7)
 handlers.get('play')();handlers.get('pause')();handlers.get('nexttrack')();handlers.get('previoustrack')();handlers.get('seekto')({seekTime:9});handlers.get('seekbackward')({});handlers.get('seekforward')({seekOffset:3})
 assert.deepEqual(calls,['resume','pause','next','prev',9,12,25])
 const original=Object.getOwnPropertyDescriptor(globalThis,'MediaMetadata')
 Object.defineProperty(globalThis,'MediaMetadata',{configurable:true,value:class {constructor(values){Object.assign(this,values)}}})
 try{
  publishMediaSession(navigator,store,{artwork:(track,resource)=>[{src:resource.id}]})
  assert.equal(navigator.mediaSession.metadata.title,'A');assert.deepEqual(navigator.mediaSession.metadata.artwork,[{src:'r'}]);assert.equal(navigator.mediaSession.playbackState,'playing');assert.deepEqual(positions.at(-1),{duration:20,position:20,playbackRate:1})
  store.playing=false;publishMediaSession(navigator,store,undefined);assert.equal(navigator.mediaSession.playbackState,'paused')
 }finally{if(original)Object.defineProperty(globalThis,'MediaMetadata',original);else delete globalThis.MediaMetadata}
 clearMediaSession(navigator);assert.ok([...handlers.values()].every(x=>x===null));assert.equal(navigator.mediaSession.metadata,null);assert.equal(navigator.mediaSession.playbackState,'none');assert.equal(positions.at(-1),undefined)
 assert.doesNotThrow(()=>bindMediaSession({},store));assert.doesNotThrow(()=>clearMediaSession({}));assert.doesNotThrow(()=>publishMediaSession({},store,null))
})

test('browser snapshot preserves unrelated state, buffered range and safe output detection',async()=>{
 const audio={currentTime:5,readyState:4,networkState:1,paused:false,ended:false,buffered:{length:2,start:i=>i?20:0,end:i=>i?25:9},canPlayType:m=>m==='audio/flac'?'probably':'',sinkId:'usb'}
 assert.deepEqual(browserMediaSnapshot(audio,{waiting:true,output:'old'},{stream:{mime:'audio/flac'}}),{waiting:true,output:'old',ready:4,network:1,buffered:9,paused:false,ended:false,support:'probably'})
 assert.equal(browserMediaSnapshot({...audio,currentTime:15},{},null).buffered,0)
 const navigator={mediaDevices:{enumerateDevices:async()=>[{kind:'audioinput',deviceId:'usb',label:'Mic'},{kind:'audiooutput',deviceId:'usb',label:'USB DAC'}]}}
 assert.deepEqual(await audioOutput(navigator,audio),{output:'USB DAC',deviceKnown:true})
 assert.deepEqual(await audioOutput({},audio),{output:'System Default',deviceKnown:false});assert.deepEqual(await audioOutput({mediaDevices:{enumerateDevices:async()=>{throw Error('denied')}}},audio),{output:'System Default',deviceKnown:false})
})

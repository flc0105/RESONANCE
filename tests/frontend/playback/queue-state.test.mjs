import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import * as q from '../../../frontend/src/features/playback/queue-state.js'
import * as r from '../../../frontend/src/features/playback/rolling-queue.js'
import {validShuffleState} from '../../../frontend/src/features/playback/queue-order.js'
import {playbackPersistence} from '../../../frontend/src/app/session/session-state.js'

const track=(id,extra={})=>({id,library_id:'lib',duration:120,...extra})
const rows=(n)=>Array.from({length:n},(_,i)=>track(String(i)))
const select=(s,i)=>{q.selectShuffle(s,i);s.index=i}
function remove(s,i){q.remapQueueRemoval(s,i);q.removeQueueEntry(s,i);s.shuffleNext=[]}
function valid(s){if(s.shuffle)assert.ok(validShuffleState(s.shuffleOrder,s.shuffleCursor,s.queue.length,s.index))}

test('queue state is standalone, filters unavailable entries and preserves duplicate entry identities',()=>{
 const s=q.queueState(),a=track('a',{item_id:'first'}),b=track('a',{item_id:'second'}),c=track('c')
 assert.equal(q.replaceQueue(s,[track('missing',{available:0})],0,false),null)
 const first=q.replaceQueue(s,[a,track('missing',{available:0}),b,c],2,false);assert.equal(first,1);select(s,first)
 assert.equal(q.currentTrack(s),b);assert.deepEqual(q.upNextIndices(s),[2]);assert.equal(q.previousQueueIndex(s),0)
 assert.ok(q.moveQueueEntry(s,1,-1));assert.equal(s.index,0);assert.equal(q.currentTrack(s),b)
 assert.ok(q.addQueueEntries(s,[track('next'),track('bad',{available:0})],true));assert.equal(s.queue[1].id,'next')
 remove(s,0);assert.equal(s.index,-1);assert.equal(q.nextQueueIndex(s),0);assert.equal(q.currentTrack(s),null)
 assert.deepEqual(q.queueState().queue,[])
})
test('queue replacement accepts a generic admission predicate and preserves original entries and selection',()=>{
 const s=q.queueState(),a=track('a',{item_id:'first'}),b=track('a',{item_id:'second'}),excluded=track('other',{available:1})
 const entries=[a,excluded,b],accept=t=>t!==excluded
 assert.equal(q.replaceQueue(s,entries,2,false,accept),1);assert.deepEqual(s.queue,[a,b]);assert.equal(s.queue[1],b);assert.equal(excluded.available,1)
 assert.equal(q.replaceQueue(s,entries,1,false,accept),0)
 assert.equal(q.replaceQueue(s,entries,0,false,()=>false),null);assert.deepEqual(s.queue,[a,b])
})
test('shuffle promotes explicit jumps, keeps duplicate IDs distinct and maintains indices on removal',()=>{
 const s=q.queueState();const list=[track('a'),track('b'),track('a'),track('c')]
 q.replaceQueue(s,list,0,true);s.shuffleOrder=[0,1,2,3];select(s,0)
 assert.equal(q.selectShuffle(s,3),true);s.index=3;assert.deepEqual(s.shuffleOrder,[0,3,1,2]);valid(s)
 assert.ok(q.moveQueueEntry(s,2,-1));assert.deepEqual(s.shuffleOrder,[0,3,2,1]);valid(s)
 remove(s,3);valid(s);assert.equal(s.index,-1);assert.deepEqual(q.upNextIndices(s),[2,1]);assert.deepEqual(q.upNextTracks(s).map(t=>t.id),['a','b'])
 select(s,q.nextQueueIndex(s));valid(s);assert.equal(s.index,2);assert.equal(q.currentTrack(s),list[2])
})
test('finite queue repeat cycle, cached shuffle plan and visible queue window are independent of media',()=>{
 const s=q.queueState();q.replaceQueue(s,rows(300),150,false);select(s,150)
 assert.deepEqual(q.queueView(s).map(x=>x.i),Array.from({length:201},(_,i)=>50+i));assert.equal(q.upNextTracks(s).length,50)
 s.index=299;assert.equal(q.nextQueueIndex(s),-1);q.cycleQueueRepeat(s);assert.equal(q.nextQueueIndex(s),0)
 q.replaceQueue(s,rows(3),0,true);s.shuffleOrder=[0,1,2];s.shuffleCursor=2;s.index=2
 const n=q.nextQueueIndex(s);assert.notEqual(n,2);assert.equal(q.nextQueueIndex(s),n);assert.ok(q.beginShuffleCycle(s));select(s,n);valid(s)
 assert.equal(q.queuePosition(s),0);assert.equal(q.previousQueueIndex(s),-1)
 q.cycleQueueRepeat(s);assert.equal(s.repeat,'one');q.cycleQueueRepeat(s);assert.equal(s.repeat,'off')
})
test('restoring surviving downloads preserves traversal and persistence format',()=>{
 const s=q.queueState();q.replaceQueue(s,rows(4),0,true);s.shuffleOrder=[0,2,3,1];s.shuffleCursor=1;s.index=2;s.position=20
 const storage=new Map(),adapter={getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}
 const persistence=playbackPersistence(adapter);assert.ok(persistence.saveQueue(s));const saved=persistence.load()
 q.retainAvailableQueue(saved,[track('0'),track('1'),track('3')]);assert.equal(saved.index,-1);assert.equal(saved.position,0)
 const restored=q.queueState();assert.equal(q.restoreQueue(restored,saved,false),false);valid(restored)
 assert.deepEqual(q.upNextTracks(restored).map(t=>t.id),['3','1']);assert.equal(restored.rollingSelection,null)
 assert.ok(storage.has('resonance.playback.v1'));assert.equal(JSON.parse(storage.get('resonance.playback.v1')).version,1)
 const broken={...saved,shuffleOrder:[0,0]};assert.equal(q.restoreQueue(q.queueState(),broken,false),true)
})
test('rolling policy snapshots request, rejects duplicate/unavailable/newly visited tracks and limits room',()=>{
 const s=q.queueState();q.replaceQueue(s,rows(3),0,true);s.shuffleOrder=[0,1,2];select(s,0);s.rollingSelection={scope:'all'};s.rollingRecent=['old'];s.rollingTotal=500
 const request=r.rollingRequest(s);assert.deepEqual(request,{selection:{scope:'all'},exclude:['0','1','2'],recent:['old'],limit:98})
 r.rememberRandom(s,'newly-visited');const items=[track('0'),track('2'),track('newly-visited'),track('missing',{available:0}),track('fresh'),track('fresh')]
 assert.deepEqual(r.acceptRollingTracks(s,{items,total:501},request.recent),{added:1,changed:true});valid(s);assert.deepEqual(q.upNextTracks(s).map(t=>t.id),['1','2','fresh'])
 assert.deepEqual(request.recent,['old']);assert.deepEqual(r.acceptRollingTracks(s,{items:rows(200).map(t=>track('extra'+t.id)),total:501},request.recent),{added:97,changed:false});assert.equal(q.upNextIndices(s).length,r.RANDOM_BATCH);valid(s)
})
test('rolling history trimming and conversion to finite queue preserve current and upcoming order',()=>{
 const s=q.queueState();q.replaceQueue(s,rows(160),0,true);s.shuffleOrder=Array.from({length:160},(_,i)=>i).reverse();s.shuffleCursor=110;s.index=s.shuffleOrder[110];s.rollingSelection={scope:'all'}
 const current=q.currentTrack(s),pending=q.upNextTracks(s);assert.ok(r.trimRandomHistory(s));assert.equal(s.shuffleCursor,50);assert.equal(q.currentTrack(s),current);assert.deepEqual(q.upNextTracks(s),pending);valid(s)
 q.materializeShuffleOrder(s);r.clearRollingQueue(s);q.toggleQueueShuffle(s);assert.equal(s.shuffle,false);assert.equal(q.currentTrack(s),current);assert.deepEqual(q.upNextTracks(s),pending);assert.equal(s.rollingSelection,null)
})
test('queue modules have only local queue imports and no browser or framework coupling',async()=>{
 const path='../../../frontend/src/features/playback/'
 for(const name of ['queue-order.js','queue-state.js','rolling-queue.js']){
  const text=await readFile(new URL(path+name,import.meta.url),'utf8')
  for(const match of text.matchAll(/^import .* from ['"]([^'"]+)['"]/gm))assert.ok(['./queue-order.js','./queue-state.js'].includes(match[1]),match[1])
  assert.doesNotMatch(text,/\b(?:Audio|HTMLAudioElement|localStorage|navigator|window|document|fetch|defineStore|usePlayer)\b/)
 }
})

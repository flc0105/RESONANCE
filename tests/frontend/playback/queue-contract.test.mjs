import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {queueState,currentTrack,upNextIndices,selectShuffle,nextQueueIndex,previousQueueIndex,beginShuffleCycle,addQueueEntries,remapQueueRemoval,removeQueueEntry,moveQueueEntry} from '../../../frontend/src/features/playback/queue-state.js'
const fixtures=JSON.parse(readFileSync(new URL('../../fixtures/playback-queue-contract.json',import.meta.url)))
const tracks=ids=>ids.map(id=>({id,available:1}))
for(const f of fixtures)test('shared queue contract: '+f.name,()=>{
 const x=f.initial,s={...queueState(),queue:tracks(x.ids),index:x.index,shuffle:x.shuffle,shuffleOrder:[...x.order],shuffleCursor:x.cursor,repeat:x.repeat}
 const select=i=>{if(i>=0){selectShuffle(s,i);s.index=i}}
 for(const t of f.steps){
  switch(t.action){case 'remove':remapQueueRemoval(s,t.index);removeQueueEntry(s,t.index);break;case 'next':{const i=nextQueueIndex(s);if(i>=0){beginShuffleCycle(s);select(i)}break}case 'prev':select(previousQueueIndex(s));break;case 'addNext':addQueueEntries(s,tracks(t.ids),true);break;case 'select':select(t.index);break;case 'move':moveQueueEntry(s,t.index,t.delta);break;default:assert.fail(t.action)}
  const actual={ids:s.queue.map(t=>t.id),index:s.index,order:s.shuffleOrder,cursor:s.shuffleCursor,current:currentTrack(s)?.id??null,upNext:upNextIndices(s).map(i=>s.queue[i].id)}
  for(const [k,v] of Object.entries(t.expect||{}))assert.deepEqual(actual[k],v,`${t.action}.${k}`)
 }
})

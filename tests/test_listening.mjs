import test from 'node:test'
import assert from 'node:assert/strict'
import {webcrypto} from 'node:crypto'
import {ListeningSession} from '../frontend/src/listening.js'
if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:webcrypto})
const total=e=>e.segments.reduce((sum,s)=>sum+s.seconds,0)
test('listening reports below threshold and keeps the same session across pause, seek and resume',()=>{
 const a=new ListeningSession('a','test');a.start(0,0,1000);a.sample(10,10000);assert.equal(a.event(),null);assert.equal(total(a.event(true)),10);a.stop();a.start(90,20000,2000);a.sample(105,35000);const e=a.event();assert.equal(total(e),15);assert.equal(e.session_id,'test');assert.equal(e.segments[0].start,2000);assert.equal(e.segments[0].end,2015);assert.equal(a.event(),null)
})
test('rejects seek jump, stops buffering and preserves actual repeated audio',()=>{
 const c=new ListeningSession('c','seek');c.start(0,0,1000);c.sample(80,1000);assert.equal(c.unreported,0);c.stop();c.sample(90,11000);assert.equal(c.unreported,0);c.start(90,11000,2000);c.sample(100,21000);assert.equal(total(c.event(true)),10);c.stop();c.start(90,22000,2011);c.sample(100,32000);assert.equal(total(c.event(true)),10)
})
test('segments stay immutable after sending; pause and wall clock gaps are not merged',()=>{
 const e=new ListeningSession('long','same');e.start(0,0,1000);e.sample(15,15000);const first=e.event();e.sample(30,30000);const second=e.event();assert.equal(total(first),15);assert.equal(total(second),15);assert.notEqual(first.segments[0].id,second.segments[0].id);e.stop();e.start(30,40000,9000);e.sample(32,42000);const third=e.event(true);assert.equal(third.segments[0].start,9000);assert.equal(total(third),2)
})

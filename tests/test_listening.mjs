import assert from 'node:assert/strict'
import {ListeningSession,playThreshold} from '../frontend/src/listening.js'
const a=new ListeningSession('a',180,'test')
a.start(0,0);a.sample(15,15000);assert.equal(a.event(),null);a.stop();a.start(90,20000);a.sample(105,35000);assert.equal(a.event().listened,30);assert.equal(a.event(),null)
const b=new ListeningSession('b',29,'short');b.start(0,0);b.sample(25,25000);assert.equal(b.event(),null);b.sample(27,27000);assert.equal(b.event().listened,27)
const c=new ListeningSession('c',120,'seek');c.start(0,0);c.sample(80,1000);assert.equal(c.listened,0);c.stop();c.sample(90,11000);assert.equal(c.listened,0);c.start(90,11000);c.sample(100,21000);assert.equal(c.listened,10)
const d=new ListeningSession('c',120,'new');d.start(0,0);d.sample(30,30000);assert.equal(d.event().session_id,'new');assert.equal(playThreshold(30),27)
console.log('4 listening regression scenarios passed')

// Cumulative reports use the same session ID, including the final partial interval.
const e=new ListeningSession('long',180,'same');e.start(0,0);e.sample(30,30000);assert.equal(e.event().listened,30);e.sample(43,43000);assert.equal(e.event(),null);e.sample(45,45000);assert.deepEqual(e.event(),{track_id:'long',session_id:'same',listened:45});e.sample(52,52000);assert.equal(e.event(true).listened,52);assert.equal(e.event(true),null);e.stop();e.sample(80,80000);assert.equal(e.event(true),null)

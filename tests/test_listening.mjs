import assert from 'node:assert/strict'
import {ListeningSession,playThreshold} from '../frontend/src/listening.js'
const a=new ListeningSession('a',180,'test')
a.start(0,0);a.sample(15,15000);assert.equal(a.event(),null);a.stop();a.start(90,20000);a.sample(105,35000);assert.equal(a.event().listened,30);assert.equal(a.event(),null)
const b=new ListeningSession('b',29,'short');b.start(0,0);b.sample(25,25000);assert.equal(b.event(),null);b.sample(27,27000);assert.equal(b.event().listened,27)
const c=new ListeningSession('c',120,'seek');c.start(0,0);c.sample(80,1000);assert.equal(c.listened,0);c.stop();c.sample(90,11000);assert.equal(c.listened,0);c.start(90,11000);c.sample(100,21000);assert.equal(c.listened,10)
const d=new ListeningSession('c',120,'new');d.start(0,0);d.sample(30,30000);assert.equal(d.event().session_id,'new');assert.equal(playThreshold(30),27)
console.log('4 listening regression scenarios passed')

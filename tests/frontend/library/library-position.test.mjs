import test from 'node:test'
import assert from 'node:assert/strict'
import {createLibraryPositions,fetchLibraryPages} from '../../../frontend/src/features/library/library-position.js'
test('each route and query has independent scroll and loaded-count state',()=>{
 const s=createLibraryPositions();s.remember('/albums',710,200);s.remember('/tracks',2880,300);s.remember('/tracks?q=A',150,100);s.remember('/albums/a',420,12)
 assert.deepEqual(s.get('/albums'),{top:710,count:200});assert.deepEqual(s.get('/tracks'),{top:2880,count:300});assert.deepEqual(s.get('/tracks?q=A'),{top:150,count:100});assert.deepEqual(s.get('/albums/a'),{top:420,count:12});assert.deepEqual(s.get('/tracks?q=B'),{top:0,count:0});s.clear();assert.equal(s.get('/tracks').count,0)
})
test('bounded navigation state and validated coordinates',()=>{const s=createLibraryPositions(2);s.remember('a',-3,100);assert.equal(s.get('a').top,0);s.remember('b',200,200);s.remember('a',30,100);s.remember('c',5,1);assert.equal(s.get('b').count,0);s.remember('a',NaN,0);assert.equal(s.get('a').top,30)})
test('restoration fetches enough fresh items in server-safe pages',async()=>{const calls=[];const r=await fetchLibraryPages(async(offset,limit)=>{calls.push([offset,limit]);return {items:Array.from({length:Math.min(limit,1500-offset)},(_,i)=>offset+i),total:1500}},{count:1200,pageSize:500});assert.equal(r.items.length,1200);assert.equal(r.items.at(-1),1199);assert.deepEqual(calls,[[0,500],[500,500],[1000,200]])})
test('load more and shorter library do not overfetch or loop',async()=>{const calls=[];const r=await fetchLibraryPages(async(offset,limit)=>{calls.push([offset,limit]);return {items:Array.from({length:Math.max(0,Math.min(limit,250-offset))},(_,i)=>offset+i),total:250}},{offset:200,count:100});assert.equal(r.items.length,50);assert.deepEqual(calls,[[200,100]])})
test('late API response is ignored after navigation',async()=>{let current=true;let calls=0;const r=await fetchLibraryPages(async()=>{calls++;current=false;return {items:[1],total:100}},{count:100,isCurrent:()=>current});assert.equal(r,null);assert.equal(calls,1)})

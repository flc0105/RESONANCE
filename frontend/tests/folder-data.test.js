import test from 'node:test'
import assert from 'node:assert/strict'
import {createFolderLoader,folderSummary} from '../src/folder-data.js'

test('tree and list share request and cache per revision',async()=>{
 let calls=0,finish
 const loader=createFolderLoader(()=>{calls++;return new Promise(resolve=>finish=resolve)})
 const a=loader.load('root','Album',1),b=loader.load('root','Album',1)
 assert.equal(a,b);await Promise.resolve();assert.equal(calls,1)
 finish([{name:'song'}]);assert.deepEqual(await a,[{name:'song'}]);assert.deepEqual(loader.peek('root','Album',1),[{name:'song'}]);await loader.load('root','Album',1);assert.equal(calls,1)
 const c=loader.load('root','Album',2);await Promise.resolve();assert.equal(calls,2);finish([]);await c;assert.deepEqual(loader.peek('root','Album',2),[])
})
test('late old revision does not overwrite new directory cache',async()=>{
 const ends=[];const loader=createFolderLoader(()=>new Promise(resolve=>ends.push(resolve)))
 const a=loader.load('a','x',1),b=loader.load('a','x',2);await Promise.resolve();ends[1]([{name:'new'}]);await b;ends[0]([{name:'old'}]);await a;assert.deepEqual(loader.peek('a','x',2),[{name:'new'}])
})
test('failure can retry, counts clearly describe indexed audio',async()=>{
 let calls=0;const loader=createFolderLoader(async()=>{if(++calls===1)throw new Error('offline');return []});await assert.rejects(loader.load('r','',1));await loader.load('r','',1);assert.equal(calls,2);assert.equal(folderSummary({music_count:2,music_size:1048576}),'2 首音乐 · 1.0 MiB')
})

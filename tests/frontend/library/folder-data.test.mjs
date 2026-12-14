import test from 'node:test'
import assert from 'node:assert/strict'
import {createFolderLoader,folderSummary} from '../../../frontend/src/features/folders/folder-data.js'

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

test('directory search bounds concurrency, preserves independent errors and supports single-root retry',async()=>{
 const {createFolderSearch}=await import('../../../frontend/src/features/folders/folder-data.js')
 const calls=[],deferred=[],search=createFolderSearch((root,path,q,signal)=>new Promise((resolve,reject)=>{calls.push({root,path,q,signal});deferred.push({resolve,reject})}))
 const settle=()=>new Promise(resolve=>setImmediate(resolve))
 const tasks=['a','b','c','d'].map(id=>search.request(id,'','Aimer'))
 await settle();assert.deepEqual(calls.map(x=>x.root),['a','b'])
 deferred[1].reject(new Error('Offline'));assert.deepEqual(await tasks[1],{rows:[],error:'Offline'});await settle();assert.equal(calls[2].root,'c')
 deferred[0].resolve([{rel:'same'}]);assert.deepEqual(await tasks[0],{rows:[{rel:'same'}],error:''});await settle();assert.equal(calls[3].root,'d')
 const retry=search.request('b','','Aimer');await settle();assert.equal(calls.length,4)
 deferred[2].resolve([]);await tasks[2];await settle();assert.equal(calls[4].root,'b')
 deferred[3].resolve([{rel:'same'}]);deferred[4].resolve([{rel:'recovered'}]);assert.deepEqual(await retry,{rows:[{rel:'recovered'}],error:''});await tasks[3]
 assert.ok(calls.every(x=>x.path===''&&x.q==='Aimer'))
})
test('directory search discards active and queued work when switching keywords or leaving',async()=>{
 const {createFolderSearch}=await import('../../../frontend/src/features/folders/folder-data.js')
 const calls=[],deferred=[],search=createFolderSearch((root,path,q,signal)=>new Promise(resolve=>{calls.push({root,path,q,signal});deferred.push(resolve)}))
 const settle=()=>new Promise(resolve=>setImmediate(resolve))
 const old=['a','b','c','d'].map(id=>search.request(id,'','old'));await settle();search.cancel()
 assert.ok(calls.every(x=>x.signal.aborted));assert.equal(await old[2],null);assert.equal(await old[3],null)
 const fresh=search.request('c','Album','new');deferred[0]([{rel:'old'}]);deferred[1]([{rel:'old'}]);assert.equal(await old[0],null);assert.equal(await old[1],null);await settle()
 assert.deepEqual(calls.map(x=>[x.root,x.path,x.q]),[['a','','old'],['b','','old'],['c','Album','new']]);deferred[2]([{rel:'new'}]);assert.deepEqual(await fresh,{rows:[{rel:'new'}],error:''})
})

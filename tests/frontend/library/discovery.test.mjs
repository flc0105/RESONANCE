import {readFeatureSource,featureScript} from '../fixtures/feature-page-fixture.mjs'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {playlistTracks,trackSortOptions,favoriteSortOption} from '../../../frontend/src/features/library/track-sort.js'
import {readListFilters,saveListFilters} from '../../../frontend/src/app/session/session-state.js'
const rows=[{id:'a',artist:'Zeta',title:'Alpha',mtime:999,added_at:100,favorite_added:'2026-02-01'},{id:'b',artist:'Alpha',title:'Zulu',mtime:1,added_at:300,favorite_added:'2026-01-01'},{id:'c',artist:'Alpha',title:'Beta',mtime:500,added_at:200}]
const ids=items=>items.map(x=>x.id)
test('playlist sort and filter do not mutate the stored manual order',()=>{
 const saved=Object.freeze(rows.slice())
 for(const [sort,expected] of [['',['a','b','c']],['artist',['c','b','a']],['title',['a','c','b']],['recent',['b','c','a']],['plays',['c','a','b']],['favorite_added',['a','b','c']]])
   assert.deepEqual(ids(playlistTracks(saved,{sort,counts:{a:2,b:1,c:3}})),expected)
 assert.deepEqual(ids(playlistTracks(saved,{favoriteOnly:true,favorites:['c','a'],sort:'recent'})),['c','a'])
 assert.deepEqual(ids(saved),['a','b','c'])
})
test('playlist and folder entry points preserve original actions and cache scope',async()=>{
 const src=readFeatureSource
 const playlist=await src('features/collections/PlaylistsView.vue'),folder=await src('features/folders/FoldersView.vue'),node=await src('features/folders/components/FolderNode.vue')
 assert.match(playlist,/label:'自定义顺序'/)
 assert.match(playlist,/p.playList\(visible,0,false\)/)
 assert.match(playlist,/if\(!reorderable.value\)return/)
 assert.match(playlist,/:items="visible" editable :reorderable="reorderable"/)
 assert.match(folder,/searchTerm.value\?null:loader.peek/)
 assert.match(folder,/folderSearch.request\(id,searchPath.value,searchTerm.value\)/)
 assert.match(folder,/class="track-search-form folder-search"/)
 assert.match(node,/!path\?HardDrive:expanded\?FolderOpen:Folder/)
})

test('playlist restores per-identity local filters without navigation or rewriting manual order',async()=>{
 const source=await readFeatureSource('features/collections/PlaylistsView.vue'),script=featureScript(source)
 const data=new Map(),storage={getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)},route={params:{id:'1'}},calls=[],watches=[]
 const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
 const init=()=>{const args={ref,computed,watch:(source,cb,opts)=>{watches.push([source,cb]);if(opts?.immediate&&source?.value!==undefined)cb(source.value)},useRoute:()=>route,useRouter:()=>({push:()=>calls.push('navigation')}),useLibrary:()=>({favorites:['a','c'],counts:{}}),usePlayer:()=>({}),getWorkspace:()=>({}),browserStorage:()=>storage,readListFilters,saveListFilters,playlistTracks,trackSortOptions,favoriteSortOption};return new Function(...Object.keys(args),script+'\nreturn {id,pl,sort,favoriteOnly,visible,reorderable,setFilter}')(...Object.values(args))}
 const first=init();first.pl.value={items:rows};first.setFilter('sort','recent');first.setFilter('favorite','1');assert.deepEqual(ids(first.visible.value),['c','a']);assert.equal(first.reorderable.value,false)
 route.params.id='2';watches.filter(([source])=>source===first.id).forEach(([,cb])=>cb('2'));assert.equal(first.sort.value,'');assert.equal(first.favoriteOnly.value,false)
 route.params.id='1';const restored=init();restored.pl.value={items:rows};assert.equal(restored.sort.value,'recent');assert.equal(restored.favoriteOnly.value,true);assert.deepEqual(ids(restored.visible.value),['c','a'])
 restored.setFilter('sort','');restored.setFilter('favorite','');assert.equal(restored.reorderable.value,true);assert.deepEqual(ids(restored.visible.value),['a','b','c']);assert.deepEqual(readListFilters(storage,'/playlists/1'),{});assert.deepEqual(calls,[])
})


test('playlist batch selection is visible-scope and ordered; removal uses one scoped request',async()=>{
 const text=await readFeatureSource('features/collections/PlaylistsView.vue'),script=featureScript(text)
 const route={params:{id:'7'}},calls=[],watches=[],library={favorites:['a','c'],counts:{},choose:t=>calls.push(['choose',t.map(x=>x.id)]),refreshPlaylists:async()=>{},notify:()=>{}}
 const items=rows.map((t,i)=>({...t,item_id:100+i})),ref=value=>({value}),computed=fn=>({get value(){return fn()}})
 const deps={ref,computed,watch:(source,cb,opts)=>{watches.push([source,cb]);if(opts?.immediate&&source?.value!==undefined)cb(source.value)},useRoute:()=>route,useRouter:()=>({}),useLibrary:()=>library,usePlayer:()=>({}),getWorkspace:()=>({}),browserStorage:()=>null,readListFilters:()=>({}),saveListFilters:()=>{},playlistTracks,trackSortOptions,favoriteSortOption,api:async(...args)=>{calls.push(args);return {items:[items[1]]}}}
 const s=new Function(...Object.keys(deps),script+'\nreturn {id,pl,visible,sort,favoriteOnly,selecting,selectedItems,selectedTracks,toggleSelection,toggleAll,endSelection,addSelection,removeSelection,batchRemoveOpen}')(...Object.values(deps))
 s.pl.value={items};s.selecting.value=true;s.toggleSelection(102,true);s.toggleSelection(100,true);s.toggleSelection(999,true)
 assert.deepEqual(s.selectedTracks.value.map(t=>t.id),['a','c']);s.addSelection();assert.deepEqual(calls[0],['choose',['a','c']])
 s.favoriteOnly.value=true;watches.find(([source])=>Array.isArray(source)&&source.includes(s.sort))[1]();assert.deepEqual(s.selectedItems.value,[])
 s.toggleAll(true);assert.deepEqual(s.selectedItems.value,[100,102]);s.batchRemoveOpen.value=true;await s.removeSelection()
 assert.deepEqual(calls[1],['/playlists/7/items','DELETE',{item_ids:[100,102]}]);assert.deepEqual(s.selectedItems.value,[]);assert.equal(s.batchRemoveOpen.value,false)
 route.params.id='8';watches.filter(([source])=>source===s.id).forEach(([,cb])=>cb('8'));assert.equal(s.selecting.value,false)
})

test('playlist loading distinguishes first load, retry, route change and same-playlist refresh',async()=>{
 const text=await readFeatureSource('features/collections/PlaylistsView.vue'),script=featureScript(text),route={params:{id:'1'}},pending=[]
 const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
 const deps={ref,computed,watch:()=>{},useRoute:()=>route,useRouter:()=>({}),useLibrary:()=>({favorites:[],counts:{}}),usePlayer:()=>({}),getWorkspace:()=>({}),browserStorage:()=>null,readListFilters:()=>({}),saveListFilters:()=>{},playlistTracks,trackSortOptions,favoriteSortOption,api:path=>new Promise((resolve,reject)=>pending.push({path,resolve,reject}))}
 const vm=new Function(...Object.keys(deps),script+'\nreturn {id,pl,loading,err,load}')(...Object.values(deps))
 const first=vm.load();assert.equal(vm.loading.value,true);assert.equal(vm.pl.value,null);pending[0].reject(Error('unavailable'));await first;assert.equal(vm.err.value,'unavailable');assert.equal(vm.loading.value,false)
 const retry=vm.load();const one={id:1,name:'One',items:[]};pending[1].resolve(one);await retry;assert.equal(vm.pl.value,one);assert.equal(vm.err.value,'')
 const refresh=vm.load();assert.equal(vm.pl.value,one);assert.equal(vm.loading.value,true);route.params.id='2';const other=vm.load();assert.equal(vm.pl.value,null);pending[2].resolve({...one,name:'stale'});await refresh;assert.equal(vm.loading.value,true);assert.equal(vm.pl.value,null);const two={id:2,name:'Two',items:[]};pending[3].resolve(two);await other;assert.equal(vm.pl.value,two);assert.equal(vm.loading.value,false)
 assert.match(text,/id&&loading&&!pl/);assert.match(text,/@click="load\(\)">重试/)
})

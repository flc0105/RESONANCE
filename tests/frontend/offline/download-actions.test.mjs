import test from 'node:test'
import assert from 'node:assert/strict'
import {src,script,instantiate,ref,computed} from '../fixtures/ui-action-fixture.mjs'
import {artistCreditLookupKey} from '../../../frontend/src/features/library/artist-credit.js'

test('download actions preserve offline-only playback, confirmation, selection and local deletion',async()=>{
  const text=await src('features/offline/DownloadsView.vue')
  const listRows=[{id:'a',track:{title:'One',artist:'Artist',album_id:'album/a',artist_links:[{text:'Artist',id:7}]},bytes:20},{id:'b',track:{title:'Two'},bytes:30}]
  for(const offline of [false,true]){
    let busy=false,rows=listRows.slice(),updateCredits,identityChanged=false;const calls=[]
    const p={queue:[{id:'a'},{id:'b'}],remove:i=>{calls.push(['queue remove',i]);p.queue.splice(i,1)},playList:(...a)=>calls.push(['play',...a]),add:(items,next)=>calls.push(['add',items,next])}
    const state=instantiate(text,{ref,shallowRef:ref,computed,artistCreditLookupKey,inject:()=>({read:async id=>{const track=listRows.find(r=>r.id===id)?.track;return track?{id,album_id:identityChanged?'new-album':track.album_id,artist_links:identityChanged?[{text:'Artist',id:8}]:track.artist_links}:null}}),watch:(sources,fn)=>{if(Array.isArray(sources))updateCredits=()=>fn([sources[0].value,0],null,()=>{})},onMounted:()=>{},useRouter:()=>({push:v=>calls.push(['route',v])}),usePlayer:()=>p,useLibrary:()=>({notify(){}}),useDownloads:()=>({busy:()=>busy,state:{jobs:[]},removed:ids=>calls.push(['removed',ids])}),isOffline:()=>offline,list:async()=>rows,remove:async ids=>{calls.push(['delete',ids]);rows=rows.filter(r=>!ids.includes(r.id))},localTrack:r=>({id:r.id}),Info:'Info',Trash2:'Trash2',ListStart:'ListStart',ListPlus:'ListPlus',Disc3:'Disc3',Users:'Users'},'{bulkActions,bulkAction,refresh,visible,localSelected,selectLocal,play,enqueue,rowActions,rowAction,deleteIds,confirmDelete,requestDelete,filter,filteredBytes}')
    await state.refresh();await updateCredits();assert.equal(state.filteredBytes.value,50);state.filter.value='one';assert.equal(state.filteredBytes.value,20);state.filter.value='';state.visible.value.forEach(r=>state.selectLocal(r.id,true));assert.deepEqual(state.localSelected.value,['a','b'])
    assert.deepEqual(state.bulkActions.value.map(x=>x.key),offline?['next','queue','delete']:['delete']);state.play('a');state.bulkAction('queue');assert.equal(calls.some(c=>c[0]==='play'),offline);assert.equal(calls.some(c=>c[0]==='add'),offline);state.bulkAction('next');if(offline)assert.deepEqual(calls.filter(c=>c[0]==='add').map(c=>c[2]),[false,true])
    assert.deepEqual(state.rowActions(listRows[0]).map(r=>r.key),offline?['info','delete']:['album','artist:7','delete']);state.rowAction('album',listRows[0]);state.rowAction('artist:7',listRows[0]);assert.deepEqual(calls.filter(c=>c[0]==='route'),offline?[]:[['route','/albums/album%2Fa'],['route','/artists/7']])
    identityChanged=true;await updateCredits();assert.deepEqual(state.rowActions(listRows[0]).map(r=>r.key),offline?['info','delete']:['artist:8','delete']);identityChanged=false;await updateCredits()
    busy=true;state.bulkAction('delete');assert.deepEqual(state.deleteIds.value,[]);state.rowAction('delete',listRows[0]);assert.deepEqual(state.deleteIds.value,[]);busy=false
    state.rowAction('delete',listRows[0]);assert.deepEqual(state.deleteIds.value,['a']);assert.ok(!calls.some(c=>c[0]==='delete'));await state.confirmDelete();assert.deepEqual(state.localSelected.value,['b']);assert.equal(p.queue.some(x=>x.id==='a'),!offline)
    state.bulkAction('delete');await state.confirmDelete();assert.equal(state.visible.value.length,0)
  }
})


test('download refresh only clears read errors and ignores stale successes and failures',async()=>{
 const text=await src('features/offline/DownloadsView.vue'),pending=[]
 const vm=instantiate(text,{ref,shallowRef:ref,inject:()=>null,artistCreditLookupKey,computed,watch:()=>{},onMounted:()=>{},useRouter:()=>({}),usePlayer:()=>({}),useLibrary:()=>({}),useDownloads:()=>({state:{jobs:[]},busy:()=>false}),isOffline:()=>false,list:()=>new Promise((resolve,reject)=>pending.push({resolve,reject})),remove:async()=>{throw Error('delete failed')}},'{refresh,readError,error,records,requestDelete,confirmDelete}')
 const first=vm.refresh();pending[0].reject(Error('read failed'));await first;assert.equal(vm.readError.value,'read failed')
 vm.requestDelete(['a']);await vm.confirmDelete();assert.equal(vm.error.value,'delete failed')
 const old=vm.refresh(),newer=vm.refresh();const rows=[{id:'b',track:{title:'B'},bytes:1}];pending[2].resolve(rows);await newer;pending[1].reject(Error('stale failure'));await old;assert.deepEqual(vm.records.value,rows);assert.equal(vm.readError.value,'');assert.equal(vm.error.value,'delete failed')
 const stale=vm.refresh(),latest=vm.refresh();pending[4].resolve([]);await latest;pending[3].resolve(rows);await stale;assert.deepEqual(vm.records.value,[])
})


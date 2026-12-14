import test from 'node:test'
import assert from 'node:assert/strict'
import {src,script,instantiate,ref,computed} from '../fixtures/ui-action-fixture.mjs'

test('manual merge is isolated from the existing related menu and requires explicit selection',async()=>{
 const text=await src('features/library/components/TrackMergeDialog.vue'),table=await src('features/library/components/TrackTable.vue'),settings=await src('features/settings/SettingsView.vue')
 assert.match(table,/v-if="getWorkspace\(\).online&&menu.t.available===0" @click="openMerge"/);assert.match(table,/function openAvailableVersions\(\)\{const m=menu.value,button=trigger;if\(m&&button\)openMenu/)
 assert.match(settings,/TrackMergeDialog v-if="invalidOpen&&getWorkspace\(\).online"/)
 const calls=[],a={id:'old',album:'A',disc:1,track:1,offset_ms:12,saved_track_meta:{meta:{},sources:{}}},b={id:'new',album:'A',disc:1,track:1,offset_ms:24,saved_track_meta:{meta:{},sources:{}}};let closed=false
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({sourceId:'old'}),defineEmits:()=>()=>closed=true,useLibrary:()=>({refresh:async()=>calls.push('refresh'),notify:()=>{},fail:()=>{}}),query:p=>new URLSearchParams(p).toString(),api:async(path,method,data)=>{calls.push([path,method,data]);if(method==='POST')return b;if(path.endsWith('/related'))return [{id:'other'},b];return {source:a,target:path.includes('target=')?b:null,signature:'merge-token'}}},'{openSource,select,merge,rows,target,choice,conflict,error}')
 await state.openSource('old');assert.equal(state.rows.value[0].id,'new');assert.equal(state.target.value,null);await state.merge();assert.ok(!calls.some(c=>c[1]==='POST'))
 await state.select('new');assert.equal(state.conflict.value,true);await state.merge();assert.ok(!calls.some(c=>c[1]==='POST'))
 state.choice.value='target';await state.merge();assert.deepEqual(calls.find(c=>c[1]==='POST')[2],{target:'new',offsets:[12,24],offset_choice:'target',metadata_preview:[a.saved_track_meta,b.saved_track_meta],metadata_choice:null,signature:'merge-token',album_choice:null,album_metadata_choice:null});assert.equal(closed,true)
})


test('unavailable management keeps page selection, filters and explicit confirmed removal',async()=>{
 const dialog=await src('features/library/components/TrackMergeDialog.vue'),table=await src('features/library/components/TrackTable.vue'),remove=await src('features/library/components/TrackRemoveDialog.vue')
 assert.match(table,/v-if="getWorkspace\(\).online&&menu.t.available===0" @click="openRemove"/)
 assert.match(dialog,/TrackRemoveDialog v-if="removal"/)
 const calls=[],rows=[{id:'a'},{id:'b'}], counts={all:3,personal:1,empty:2}
 const state=instantiate(dialog,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({}),defineEmits:()=>()=>{},useLibrary:()=>({}),query:p=>new URLSearchParams(p).toString(),api:async(path)=>{calls.push(path);return {items:path.includes('offset=100')?[{id:'c'}]:rows,total:101,counts}}},'{list,toggle,togglePage,setPersonal,selected,openRemoval,removal,personalFilter,removed,page}')
 await state.list();state.togglePage(true);assert.deepEqual(state.selected.value,['a','b']);await state.list(1);state.toggle('c',true);assert.deepEqual(state.selected.value,['a','b','c']);state.openRemoval(state.selected.value.slice());assert.deepEqual(state.removal.value.ids,['a','b','c']);await state.removed(['c']);assert.deepEqual(state.selected.value,['a','b']);assert.equal(state.page.value,1);await state.setPersonal('empty');assert.deepEqual(state.selected.value,[]);assert.ok(calls.at(-1).includes('personal=empty'));state.openRemoval(null);assert.equal(state.removal.value.ids,null)
 const req=[],emits=[],plan={ids:['a'],personal:1,signature:'remove-token',safe_only:true,protected:2,offline:0,uncertain:0}
 const confirm=instantiate(remove,{ref,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({ids:null}),defineEmits:()=> (...a)=>emits.push(a),useLibrary:()=>({refresh:async()=>{},notify:()=>{},fail:()=>{}}),api:async(path,method,data)=>{req.push([path,method,data]);return path.endsWith('/preview')?plan:{removed:1}}},'{preview,remove,plan,error}')
 await confirm.remove();assert.equal(req.length,0);await confirm.preview();assert.equal(req.length,1);assert.deepEqual(req[0][2],{ids:null});await confirm.remove();assert.deepEqual(req[1][2],{ids:['a'],safe_only:true,personal:1,signature:'remove-token'});assert.deepEqual(emits,[['removed',['a']],['close']])
})



test('same-file alias is offered without automatically selecting or merging it',async()=>{
 const text=await src('features/library/components/TrackMergeDialog.vue'),calls=[]
 const a={id:'old',album:'A',disc:1,track:1},b={id:'new',album:'B',disc:1,track:1}
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({sourceId:'old'}),defineEmits:()=>()=>{},useLibrary:()=>({}),useExtensions:()=>null,api:async(path,method)=>{calls.push([path,method]);return {source:a,target:null,same_file_targets:[b]}}},'{openSource,rows,target}')
 await state.openSource('old');assert.deepEqual(state.rows.value,[b]);assert.equal(state.target.value,null);assert.equal(calls.length,1)
})


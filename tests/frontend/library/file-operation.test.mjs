import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
const text=await readFile(new URL('../../../frontend/src/features/folders/components/FileOperationDialog.vue',import.meta.url),'utf8')
const script=text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
function fixture(action,selection){
 const calls=[],events=[],libraries=[{id:'a',name:'Streaming',online:true},{id:'b',name:'Offline',online:false},{id:'c',name:'Hi-Res',online:true}];let reject=false
 const deps={useId:()=>'file-form',ref:value=>({value}),computed:fn=>({get value(){return fn()}}),defineProps:()=>({operation:{action,selection},libraries}),defineEmits:()=>((...args)=>events.push(args)),api:async(...args)=>{calls.push(args);if(reject)throw new Error('目标名称已存在');return {library_id:'c',path:'Archive/Album',directory:true}}}
 const state=new Function(...Object.keys(deps),script+'\nreturn {name,destination,busy,error,sourceLabel,targetLabel,canSubmit,execute,close}')(...Object.values(deps))
 return {state,calls,events,fail:()=>reject=true,success:()=>reject=false}
}
test('mkdir and rename require valid names and submit only explicit confirmed changes',async()=>{
 const f=fixture('mkdir',{library_id:'a',path:'Japan',directory:true}),s=f.state;assert.equal(Boolean(s.canSubmit.value),false);s.name.value='A/B';assert.equal(Boolean(s.canSubmit.value),false);s.name.value='Album';assert.equal(s.targetLabel.value,'Streaming/Japan/Album');await s.execute();assert.deepEqual(f.calls,[['/folders/operate','POST',{action:'mkdir',library_id:'a',path:'Japan',directory:true,name:'Album'}]]);assert.equal(f.events[0][0],'done')
 const g=fixture('rename',{library_id:'c',path:'Japan/Album/song.flac',directory:false}),r=g.state;assert.equal(r.name.value,'song.flac');assert.equal(Boolean(r.canSubmit.value),false);r.name.value='new.flac';assert.equal(r.targetLabel.value,'Hi-Res/Japan/Album/new.flac');g.fail();await r.execute();assert.equal(r.error.value,'目标名称已存在');assert.deepEqual(g.events,[]);g.success();await r.execute();assert.equal(g.events[0][0],'done')
})
test('move uses the existing picker contract and prevents same-parent and descendant selection',async()=>{
 const f=fixture('move',{library_id:'a',path:'Japan/Album',directory:true}),s=f.state;assert.equal(s.canSubmit.value,false);for(const d of [{library_id:'a',rel:'Japan'},{library_id:'a',rel:'Japan/Album'},{library_id:'a',rel:'Japan/Album/Disc'},{library_id:'b',rel:''}]){s.destination.value=d;assert.equal(s.canSubmit.value,false)}
 s.destination.value={library_id:'c',rel:'Archive'};assert.equal(s.targetLabel.value,'Hi-Res/Archive/Album');assert.equal(s.canSubmit.value,true);await s.execute();assert.deepEqual(f.calls,[['/folders/operate','POST',{action:'move',library_id:'a',path:'Japan/Album',directory:true,target_library_id:'c',target_path:'Archive'}]]);assert.match(text,/<MusicLibraryPicker v-model="destination" :libraries="libraries" :disabled="busy"/)
})

import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
const text=await readFile(new URL('../../../frontend/src/features/folders/components/FileOperationDialog.vue',import.meta.url),'utf8')
const script=text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
function fixture(action,selection){
 const calls=[],events=[],roots=[{id:'a',name:'Streaming',online:true},{id:'b',name:'Offline',online:false},{id:'c',name:'Hi-Res',online:true}];let reject=false
 const deps={ref:value=>({value}),computed:fn=>({get value(){return fn()}}),defineProps:()=>({operation:{action,selection},roots}),defineEmits:()=>((...args)=>events.push(args)),api:async(...args)=>{calls.push(args);if(reject)throw new Error('目标名称已存在');return {root:'c',path:'Archive/Album',directory:true}}}
 const state=new Function(...Object.keys(deps),script+'\nreturn {name,destination,busy,error,sourceLabel,targetLabel,canSubmit,execute,close}')(...Object.values(deps))
 return {state,calls,events,fail:()=>reject=true,success:()=>reject=false}
}
test('mkdir and rename require valid names and submit only explicit confirmed changes',async()=>{
 const f=fixture('mkdir',{root:'a',path:'Japan',directory:true}),s=f.state;assert.equal(Boolean(s.canSubmit.value),false);s.name.value='A/B';assert.equal(Boolean(s.canSubmit.value),false);s.name.value='Album';assert.equal(s.targetLabel.value,'Streaming/Japan/Album');await s.execute();assert.deepEqual(f.calls,[['/folders/operate','POST',{action:'mkdir',root:'a',path:'Japan',directory:true,name:'Album'}]]);assert.equal(f.events[0][0],'done')
 const g=fixture('rename',{root:'c',path:'Japan/Album/song.flac',directory:false}),r=g.state;assert.equal(r.name.value,'song.flac');assert.equal(Boolean(r.canSubmit.value),false);r.name.value='new.flac';assert.equal(r.targetLabel.value,'Hi-Res/Japan/Album/new.flac');g.fail();await r.execute();assert.equal(r.error.value,'目标名称已存在');assert.deepEqual(g.events,[]);g.success();await r.execute();assert.equal(g.events[0][0],'done')
})
test('move uses the existing picker contract and prevents same-parent and descendant selection',async()=>{
 const f=fixture('move',{root:'a',path:'Japan/Album',directory:true}),s=f.state;assert.equal(s.canSubmit.value,false);for(const d of [{rootId:'a',rel:'Japan'},{rootId:'a',rel:'Japan/Album'},{rootId:'a',rel:'Japan/Album/Disc'},{rootId:'b',rel:''}]){s.destination.value=d;assert.equal(s.canSubmit.value,false)}
 s.destination.value={rootId:'c',rel:'Archive'};assert.equal(s.targetLabel.value,'Hi-Res/Archive/Album');assert.equal(s.canSubmit.value,true);await s.execute();assert.deepEqual(f.calls,[['/folders/operate','POST',{action:'move',root:'a',path:'Japan/Album',directory:true,target_root:'c',target_path:'Archive'}]]);assert.match(text,/<MusicLibraryPicker v-model="destination" :roots="roots" :disabled="busy"/)
})

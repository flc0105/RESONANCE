import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {query} from '../../../frontend/src/core/http/api.js'

const source=await readFile(new URL('../../../frontend/src/features/settings/components/MusicLibraryPicker.vue',import.meta.url),'utf8')
const script=source.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
function mount(api,initial={library_id:'a',rel:'old'}){
  const props={modelValue:initial,libraries:[{id:'a',name:'Purchased',path:'/music',online:true},{id:'B / 2',name:'Streaming',path:'/stream',online:true},{id:'off',name:'Archive',path:'/archive',online:false}]},emitted=[]
  let unmount
  const deps={ref:value=>({value}),computed:fn=>({get value(){return fn()}}),defineProps:()=>props,defineEmits:()=> (event,value)=>{emitted.push([event,value]);props.modelValue=value},onBeforeUnmount:f=>unmount=f,api,query}
  const state=new Function(...Object.keys(deps),script+'\nreturn {opened,library_id,rel,rows,busy,error,canConfirm,selectionLabel,crumbs,openPicker,close,showLibraries,browse,up,confirm}')(...Object.values(deps))
  return {state,props,emitted,unmount:()=>unmount()}
}
const folder=(name,rel=name)=>({name,rel,directory:true})

test('picker opens at libraries, browses nested folders lazily and commits only on confirm',async()=>{
  const calls=[];const api=async(path,method,data,signal)=>{calls.push({path,signal});return path.endsWith('path=')?[folder('日本語 & A'),{name:'song.flac',directory:false}]:[]}
  const {state:s,props,emitted}=mount(api)
  assert.equal(s.selectionLabel.value,'/music/old');s.openPicker();assert.equal(s.library_id.value,'');assert.equal(calls.length,0);assert.equal(s.canConfirm.value,false)
  await s.browse('off');assert.equal(calls.length,0)
  await s.browse('B / 2');assert.equal(calls[0].path,'/folders/B%20%2F%202?path=');assert.deepEqual(s.rows.value,[folder('日本語 & A')]);assert.equal(s.canConfirm.value,true)
  await s.browse('B / 2','日本語 & A');assert.equal(calls[1].path,'/folders/B%20%2F%202?'+new URLSearchParams({path:'日本語 & A'}).toString());assert.equal(s.rows.value.length,0);assert.equal(s.canConfirm.value,true);assert.equal(s.crumbs.value[0].name,'日本語 & A')
  assert.deepEqual(props.modelValue,{library_id:'a',rel:'old'});s.confirm();assert.deepEqual(emitted,[['update:modelValue',{library_id:'B / 2',rel:'日本語 & A'}]]);assert.equal(s.opened.value,false);assert.equal(s.selectionLabel.value,'/stream/日本語 & A')
  s.openPicker();await s.browse('a');await s.browse('a','X/Y');await s.up();assert.equal(s.rel.value,'X');await s.up();assert.equal(s.rel.value,'');await s.up();assert.equal(s.library_id.value,'');s.close();assert.equal(emitted.length,1)
})

test('picker aborts stale folder requests, rejects failed listing and preserves selection on cancel',async()=>{
  const pending=[];const {state:s,props,emitted,unmount}=mount((path,method,data,signal)=>new Promise((resolve,reject)=>pending.push({path,signal,resolve,reject})))
  s.openPicker();const first=s.browse('a');const second=s.browse('B / 2');assert.equal(pending[0].signal.aborted,true);assert.equal(s.canConfirm.value,false);s.confirm();assert.equal(emitted.length,0)
  pending[1].resolve([folder('new')]);await second;pending[0].resolve([folder('stale')]);await first;assert.equal(s.rows.value[0].name,'new')
  const failed=s.browse('B / 2','new');pending[2].reject(Error('Disk unavailable'));await failed;assert.match(s.error.value,/Disk unavailable/);assert.equal(s.canConfirm.value,false);s.confirm();assert.equal(emitted.length,0)
  const retry=s.browse('B / 2','new');s.close();assert.equal(pending[3].signal.aborted,true);pending[3].resolve([folder('ignored')]);await retry;assert.equal(s.opened.value,false);assert.equal(s.rows.value.length,0);assert.deepEqual(props.modelValue,{library_id:'a',rel:'old'})
  s.openPicker();const final=s.browse('a');unmount();assert.equal(pending[4].signal.aborted,true);pending[4].resolve([]);await final;assert.equal(emitted.length,0)
})

test('picker supports choosing the music root itself and disabled caller state',async()=>{
  const {state:s,props,emitted}=mount(async()=>[])
  props.disabled=true;s.openPicker();assert.equal(s.opened.value,false);props.disabled=false;s.openPicker();await s.browse('a');props.disabled=true;s.confirm();assert.equal(emitted.length,0);props.disabled=false;s.confirm();assert.deepEqual(emitted,[['update:modelValue',{library_id:'a',rel:''}]])
})

test('picker uses an absolute path for root and nested selections',()=>{
  const {state:s,props}=mount(async()=>[],{library_id:'a',rel:''});assert.equal(s.selectionLabel.value,'/music');props.libraries[0].path='/';assert.equal(s.selectionLabel.value,'/');props.modelValue={library_id:'a',rel:'Japanese/Live'};assert.equal(s.selectionLabel.value,'/Japanese/Live');props.libraries[0].path='/Volumes/T7/Music/';assert.equal(s.selectionLabel.value,'/Volumes/T7/Music/Japanese/Live')
})

test('library list template binds the configured collection, not the navigation action',()=>{
 assert.match(source,/v-for="r in props.libraries"/);assert.match(source,/@click="showLibraries"/)
})

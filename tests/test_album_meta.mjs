import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {registeredActions} from '../frontend/src/extensions/registry.js'
const root='../frontend/src/'
const read=file=>readFile(new URL(root+file,import.meta.url),'utf8')
const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
const script=text=>text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
function make(text,deps,names){return new Function(...Object.keys(deps),script(text)+'\nreturn {'+names+'}')(...Object.values(deps))}

test('metadata editor uses existing mounts, applies one field, edits source and saves explicitly',async()=>{
 const text=await read('components/AlbumMetaDialog.vue'),calls=[],events=[],opened=[];let dispose
 const extensions={actions:mount=>registeredActions(['organizer'],mount),open:(...args)=>opened.push(args),active:ref(null),close(){}}
 const vm=make(text,{ref,computed,onBeforeUnmount:fn=>dispose=fn,defineProps:()=>({album:{album_id:'a',album:'Album',source:'mora',date:'1990',album_meta:{meta:{},sources:{}}}}),defineEmits:()=> (...args)=>events.push(args),useExtensions:()=>extensions,api:async(...args)=>{calls.push(args);return args[2]}},'draft,sources,actions,edit,fetchField,save')
 assert.deepEqual(vm.draft.value,{});assert.equal(vm.actions.value.description.length,1);assert.equal(vm.actions.value.release_date.length,1);assert.equal(vm.actions.value.copyright.length,1)
 vm.fetchField('description',vm.actions.value.description[0]);const [action,context,accept]=opened[0];assert.equal(context.albumId,'a');assert.equal(context.field,'description')
 const data={meta:{description:'Introduction',release_date:'2025-11-21',copyright:'℗ 2025 Label'},raw:'raw'};context.cachedCandidates.mora=data
 accept({source:'mora',meta:data.meta,candidates:{mora:data}});assert.deepEqual(vm.draft.value,{description:'Introduction'});assert.equal(calls.length,0)
 vm.fetchField('release_date',vm.actions.value.release_date[0]);assert.equal(opened[1][1].cachedCandidates.mora,data)
 opened[1][2]({source:'mora',meta:data.meta});assert.deepEqual(vm.draft.value,{description:'Introduction',release_date:'2025-11-21'})
 vm.fetchField('copyright',vm.actions.value.copyright[0]);assert.equal(opened[2][1].cachedCandidates.mora,data);opened[2][2]({source:'apple',meta:{}});assert.equal(vm.draft.value.copyright,undefined);opened[2][2]({source:'mora',meta:data.meta});assert.equal(vm.draft.value.copyright,'℗ 2025 Label');assert.equal(vm.sources.value.copyright,'mora');
 vm.edit('release_date','2025');assert.equal(vm.sources.value.release_date,'manual');await vm.save()
 assert.deepEqual(calls[0].slice(0,3),['/albums/a/meta','PUT',{meta:{description:'Introduction',release_date:'2025',copyright:'℗ 2025 Label'},sources:{description:'mora',release_date:'manual',copyright:'mora'}}]);assert.equal(events[0][0],'saved')
 dispose();accept({source:'apple',meta:{description:'late'}});assert.equal(vm.draft.value.description,'Introduction')
 assert.deepEqual(registeredActions([],'album.meta.description'),[])
})

test('MetadataPanel retains whole response even when requested field missing and cancel; no raw payload sent to backend',async()=>{
 const text=await read('extensions/organizer/MetadataPanel.vue'),calls=[],events=[],cache={}
 const apple={url:'https://music.apple.com/jp/album/a/1',meta:{release_date:'2025-11-21'},raw:'large raw',format:'json'}
 function panel(field){let mount,dispose;const context={albumId:'a',field,source:'apple',cachedCandidates:cache};const vm=make(text,{ref,computed,onMounted:fn=>mount=fn,onBeforeUnmount:fn=>dispose=fn,nextTick:async()=>{},defineProps:()=>({context}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'Artist',album:'Album'}:apple}},'candidateField,metadata,fetchMetadata,acceptField');return {vm,mount,dispose}}
 const first=panel('description');await first.mount();await first.vm.fetchMetadata(apple.url);assert.equal(first.vm.candidateField.value,'');first.vm.acceptField();assert.equal(events.some(x=>x[0]==='result'),false);first.dispose();assert.equal(cache.apple.raw,'large raw')
 const second=panel('release_date');await second.mount();assert.equal(second.vm.candidateField.value,'2025-11-21');second.vm.acceptField();assert.equal(events.at(-1)[1].meta.release_date,'2025-11-21');assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,1);assert.ok(calls.every(x=>!('cachedCandidates' in x.params)));second.dispose()
})

test('Qobuz exact local ID loads once, returns selected field and reuses whole response',async()=>{
 const text=await read('extensions/organizer/MetadataPanel.vue'),cache={},calls=[],events=[]
 const data={url:'https://play.qobuz.com/album/n41jgqoxa3swa',meta:{description:'紹介\n\n©Copyright CD Journal',release_date:'2021-10-13',copyright:'(P) 2021 Sony Music Labels Inc.'},raw:'{}',format:'json',cacheOrigin:'history'}
 function panel(field){let mount,dispose;const vm=make(text,{ref,computed,onMounted:fn=>mount=fn,onBeforeUnmount:fn=>dispose=fn,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',source:'Qobuz',field,cachedCandidates:cache}}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,params)=>{calls.push({ext,action,params});return action==='metadata.context'?{artist:'TK',album:'egomaniac feedback',qobuzId:'n41jgqoxa3swa'}:data}},'provider,candidateField,acceptField,fetchMetadata,metadata');return {vm,mount,dispose}}
 const a=panel('description');await a.mount();assert.equal(a.vm.provider.value,'qobuz');assert.equal(a.vm.candidateField.value,data.meta.description);a.vm.acceptField();assert.equal(events.at(-1)[1].source,'qobuz');a.dispose()
 const b=panel('release_date');await b.mount();assert.equal(b.vm.candidateField.value,'2021-10-13');b.vm.acceptField();assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,1);assert.ok(calls.every(x=>x.ext==='organizer'));await b.vm.fetchMetadata(data.url,true);assert.equal(calls.at(-1).params.refresh,true);b.dispose();const c=panel('copyright');await c.mount();assert.equal(c.vm.candidateField.value,data.meta.copyright);c.vm.acceptField();assert.equal(events.at(-1)[1].meta.copyright,data.meta.copyright);assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,2);c.dispose()
})

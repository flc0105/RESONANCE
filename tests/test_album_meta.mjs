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
 const b=panel('release_date');await b.mount();assert.equal(b.vm.candidateField.value,'2021-10-13');b.vm.acceptField();assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,1);assert.ok(calls.every(x=>x.ext==='organizer'));await b.vm.fetchMetadata(data.url,true);assert.equal(calls.at(-1).params.refresh,true);b.dispose();const c=panel('copyright');await c.mount();assert.equal(c.vm.provider.value,'apple');assert.equal(c.vm.candidateField.value,'');await c.vm.fetchMetadata('123');assert.equal(c.vm.candidateField.value,data.meta.copyright);c.vm.acceptField();assert.equal(events.at(-1)[1].meta.copyright,data.meta.copyright);assert.equal(events.at(-1)[1].source,'apple');assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,3);c.dispose()
})


test('Genre editor defaults to Apple independently, receives arrays and preserves manual spelling',async()=>{
 const text=await read('components/AlbumMetaDialog.vue'),opened=[],calls=[]
 const extensions={actions:mount=>registeredActions(['organizer'],mount),open:(...args)=>opened.push(args)}
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',source:'Qobuz',album_meta:{meta:{copyright:'© Label'},sources:{copyright:'qobuz'}}}}),defineEmits:()=>()=>{},useExtensions:()=>extensions,api:async(...args)=>{calls.push(args);return args[2]}},'draft,sources,actions,edit,fetchField,save')
 assert.equal(vm.actions.value.genre.length,1)
 vm.fetchField('genre',vm.actions.value.genre[0]);assert.equal(opened[0][1].selectedProvider,'apple')
 opened[0][2]({source:'qobuz',meta:{genre:['Rock'],copyright:'other'}})
 assert.deepEqual(vm.draft.value,{genre:['Rock'],copyright:'© Label'});assert.equal(vm.sources.value.genre,'qobuz')
 vm.fetchField('genre',vm.actions.value.genre[0]);assert.equal(opened[1][1].selectedProvider,'qobuz')
 opened[1][2]({source:'apple',meta:{genre:[]}});assert.deepEqual(vm.draft.value.genre,['Rock'])
 vm.edit('genre','J-Pop\nEDM');assert.equal(vm.sources.value.genre,'manual');await vm.save();assert.deepEqual(calls[0][2].meta.genre,['J-Pop','EDM'])
 assert.deepEqual(registeredActions([],'album.meta.genre'),[])
})

test('Genre selection reuses Japanese response with one localized lookup, defaults to first meaningful category and only returns selected names',async()=>{
 const text=await read('extensions/organizer/MetadataPanel.vue'),calls=[],events=[];let mount,dispose
 const raw={url:'https://music.apple.com/jp/album/a/1',meta:{description:'日本語',genre:['J-Pop','ミュージック','アニメ']},raw:'raw'},cache={apple:raw}
 const localized={...raw,genreLocaleAttempted:true,meta:{...raw.meta,genre:['Music','J-Pop','Anime']}}
 const vm=make(text,{ref,computed,onMounted:fn=>mount=fn,onBeforeUnmount:fn=>dispose=fn,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'genre',source:'Qobuz',cachedCandidates:cache}}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'Artist',album:'Album'}:localized}},'provider,candidateField,acceptField,toggleGenre,switchProvider,setMetadata')
 await mount();assert.equal(vm.provider.value,'apple');assert.deepEqual(vm.candidateField.value,['J-Pop']);assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,1)
 vm.toggleGenre('Anime',true);vm.acceptField();assert.deepEqual(events.at(-1)[1].meta.genre,['J-Pop','Anime']);assert.deepEqual(cache.apple.meta.genre,['Music','J-Pop','Anime'])
 vm.toggleGenre('Anime',false);vm.toggleGenre('J-Pop',false);assert.equal(vm.candidateField.value,'');const count=events.length;vm.acceptField();assert.equal(events.length,count)
 await vm.switchProvider('mora');vm.setMetadata({meta:{copyright:'© Label'}});assert.equal(vm.candidateField.value,'')
 await vm.switchProvider('apple');assert.deepEqual(vm.candidateField.value,['J-Pop']);assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,1);dispose()
})

test('Composer editor loads complete album independently, fills only empty rows, restores tags and saves dirty rows atomically',async()=>{
 const text=await read('components/AlbumMetaDialog.vue'),calls=[],events=[],opened=[]
 const extensions={actions:mount=>registeredActions(['organizer'],mount),open:(...args)=>opened.push(args),active:ref(null),close(){}}
 const rows=[{id:'a',title:'A',track_meta:{meta:{composer:['Local']},sources:{composer:'tag'}},tag_composer:['Local']},{id:'b',title:'B',track_meta:{meta:{},sources:{}},tag_composer:[]},{id:'c',title:'C',track_meta:{meta:{composer:[]},sources:{composer:'manual'}},tag_composer:['Original']}]
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album:'Album',source:'Qobuz',album_meta:{meta:{genre:['Rock']},sources:{genre:'apple'}}}}),defineEmits:()=> (...args)=>events.push(args),useExtensions:()=>extensions,api:async(...args)=>{calls.push(args);return args[1]==='GET'?rows:args[2]}},'trackRows,loadTracks,trackActions,fetchComposers,replaceExisting,trackChanges,restoreTag,editComposer,save,switchTab')
 await vm.loadTracks();await vm.loadTracks();assert.equal(calls.length,1);assert.equal(vm.trackRows.value.length,3)
 vm.fetchComposers(vm.trackActions.value[0]);assert.equal(opened[0][1].selectedProvider,'apple')
 const result={source:'apple',trackCredits:rows.map(r=>({id:r.id,matched:true,composer:['Online','Other']}))}
 opened[0][2](result);assert.deepEqual(vm.trackChanges.value,[{id:'b',meta:{composer:['Online','Other']},sources:{composer:'apple'}}]);assert.deepEqual(vm.trackRows.value[0].composer,['Local']);assert.deepEqual(vm.trackRows.value[2].composer,[])
 vm.replaceExisting.value=true;vm.fetchComposers(vm.trackActions.value[0]);opened[1][2](result);assert.equal(vm.trackChanges.value.length,3)
 vm.restoreTag(vm.trackRows.value[0]);vm.editComposer(vm.trackRows.value[2],['Manual; Second','A & B']);await vm.save()
 assert.deepEqual(calls[1][2],{meta:{genre:['Rock']},sources:{genre:'apple'},track_changes:[{id:'a',meta:{},sources:{}},{id:'b',meta:{composer:['Online','Other']},sources:{composer:'apple'}},{id:'c',meta:{composer:['Manual; Second','A & B']},sources:{composer:'manual'}}]})
 assert.equal(events[0][0],'saved')
 assert.match(text,/width:min\(720px,calc\(100vw - 32px\)\)/)
})

test('Composer panel defaults to Apple, reuses full cache, selects matched nonempty Composer fields only',async()=>{
 const text=await read('extensions/organizer/MetadataPanel.vue'),calls=[],events=[];let mount,dispose
 const data={url:'123',raw:'raw',meta:{genre:['Rock']},trackCredits:[{id:'a',matched:true,composer:['A']},{id:'b',matched:false,composer:[]},{id:'c',matched:true,composer:['澤野弘之']},{id:'d',matched:true,composer:[]},{id:'e',matched:false,composer:['Not matched']}]}
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'composer',source:'Qobuz',cachedCandidates:{apple:{url:'123',raw:'raw',meta:{genre:['Rock']}}}}}),defineEmits:()=> (...a)=>events.push(a),dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'Artist',album:'Album'}:data}},'provider,selectedTracks,acceptField,candidateField')
 await mount();assert.equal(vm.provider.value,'apple');assert.deepEqual(vm.selectedTracks.value,['a','c']);assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,1)
 vm.acceptField();assert.deepEqual(events.at(-1)[1].trackCredits,[data.trackCredits[0],data.trackCredits[2]]);dispose()
})

test('linked catalog identities reload automatically in a new dialog, no search and Apple copyright default',async()=>{
 const text=await read('extensions/organizer/MetadataPanel.vue'),calls=[],events=[];let mount,dispose
 const links={apple:'123',mora:'https://mora.jp/package/label/id/',qobuz:'n41jgqoxa3swa'}
 const data={url:'https://music.apple.com/jp/album/a/123',meta:{copyright:'℗ Label'},cacheOrigin:'cache'}
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'copyright',source:'Qobuz',selectedProvider:'qobuz'}}),defineEmits:()=> (...a)=>events.push(a),dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'Artist',album:'Album',links}:data}},'provider,candidateField,acceptField,switchProvider')
 await mount();assert.equal(vm.provider.value,'apple');assert.equal(calls.at(-1).params.url,'123');assert.equal(vm.candidateField.value,'℗ Label');vm.acceptField();assert.equal(events.at(-1)[1].productRef,data.url)
 await vm.switchProvider('mora');assert.equal(calls.at(-1).params.url,links.mora);assert.ok(calls.every(c=>c.action!=='metadata.search'));dispose()
})

test('confirmed product link is saved in same request; pending Token input is committed before save',async()=>{
 const text=await read('components/AlbumMetaDialog.vue'),calls=[],opened=[]
 const extensions={actions:mount=>registeredActions(['organizer'],mount),open:(...a)=>opened.push(a)}
 const rows=[{id:'a',title:'Song',track_meta:{meta:{composer:['A; B']},sources:{composer:'tag'}}}]
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'album',album:'Album'}}),defineEmits:()=>()=>{},useExtensions:()=>extensions,api:async(...a)=>{calls.push(a);return a[1]==='GET'?rows:a[2]}},'actions,fetchField,loadTracks,trackRows,setTokenEditor,editComposer,save')
 await vm.loadTracks();vm.fetchField('copyright',vm.actions.value.copyright[0]);opened[0][2]({source:'apple',productRef:'123',meta:{copyright:'℗ Label'}})
 vm.setTokenEditor('a',{commit:()=>vm.editComposer(vm.trackRows.value[0],['A; B','C & D'])});await vm.save()
 assert.deepEqual(calls.at(-1)[2].links,{apple:'123'});assert.deepEqual(calls.at(-1)[2].track_changes[0].meta.composer,['A; B','C & D'])
 assert.match(text,/<UiTokenInput/);assert.doesNotMatch(text,/rows="2"/);assert.match(text,/align-items:center/)
})

test('Token input preserves punctuation, commits on Enter, ignores IME confirmation, edits and removes independently',async()=>{
 const text=await read('components/ui/UiTokenInput.vue'),props={modelValue:['A; B'],label:'Composer'},events=[]
 const vm=make(text,{ref,nextTick:async()=>{},defineProps:()=>props,defineEmits:()=> (name,value)=>{events.push(value);props.modelValue=value},defineExpose:()=>{}},'draft,commit,edit,remove,onKey')
 vm.draft.value='C & D';vm.onKey({key:'Enter',isComposing:true});assert.equal(events.length,0)
 vm.onKey({key:'Enter',preventDefault(){}});assert.deepEqual(props.modelValue,['A; B','C & D'])
 await vm.edit(0);vm.draft.value='X, Y; Z';vm.commit();assert.deepEqual(props.modelValue,['X, Y; Z','C & D'])
 vm.remove(1);assert.deepEqual(props.modelValue,['X, Y; Z']);vm.draft.value='another';vm.commit();assert.deepEqual(props.modelValue,['X, Y; Z','another'])
})

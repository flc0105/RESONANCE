import {metadataChanges} from '../../../frontend/src/features/metadata/metadata-changes.js'
import '../fixtures/metadata-catalog.mjs'
import * as trackValue from '../../../frontend/src/features/metadata/track-value.js'
import * as trackDraft from '../../../frontend/src/features/metadata/track-draft.js'
import {acceptedMetadataEdits} from '../../../frontend/src/features/metadata/accepted-edits.js'
import {ID as metadataID,NAME as metadataName} from '../../../frontend/src/extensions/online_metadata_manager/index.js'
import {ID as organizerID} from '../../../frontend/src/extensions/album_organizer/index.js'
import {metadataSourceLabel,normalizeMetadataSources} from '../../../frontend/src/features/metadata/metadata-source-labels.js'
import {BATCH_CONFIRM_MOUNT} from '../../../frontend/src/extensions/online_metadata_manager/editor-actions.js'
import {Mount,SettingsAction} from '../../../frontend/src/extensions/extension-contracts.js'
import {EditOperation} from '../../../frontend/src/features/metadata/metadata-editor.js'
import {ReleaseType,releaseTypes} from '../../../frontend/src/features/metadata/metadata-fields.js'
import {FieldStatus,MetadataAction,ProductMatch} from '../../../frontend/src/extensions/shared/catalog/contracts.js'
import * as editorResult from '../../../frontend/src/extensions/shared/catalog/editor-result.js'
const {catalogSession,singleEditorResult,stagedEditorResult}=editorResult
const fixtureCommitters=new WeakMap()
const stageFixture=(session,result)=>stagedEditorResult(result,session,fixtureCommitters.get(session))
const sessions=new WeakMap()
function sessionWithCandidates(cache){if(!sessions.has(cache)){const session={};sessions.set(cache,session);catalogSession(session).candidates=cache}for(const data of Object.values(cache))wireFixture(data);return sessions.get(cache)}
// Wire-format fixtures for hand-authored provider responses; actual adapters always send FieldResult.
function wireFixture(data){if(!data||typeof data!=='object')return data;for(const row of data.trackCredits||[])if(!row.fieldResult)row.fieldResult={status:row.matched&&trackFields.some(f=>Array.isArray(row[f.key])&&row[f.key].length)?FieldStatus.AVAILABLE:FieldStatus.UNAVAILABLE};for(const value of Object.values(data.results||{}))wireFixture(value);return data}
function acceptFixture(opened,data){const [,context,accept]=opened;if(data.association)return accept({committedLinks:data.links});const field=trackFields.find(f=>f.action===context.field);const selected=(data.trackCredits||[]).filter(r=>r.matched&&r[field?.key]?.length);return accept(stageFixture(context.editorSession,singleEditorResult(context.field,data.source,data.productRef,data.meta?.[context.field],selected,data.missingTrackIds||[])))}
const setEdits=result=>result.edits.filter(e=>e.operation===EditOperation.SET)
const clearIds=result=>result.edits.filter(e=>e.operation===EditOperation.CLEAR).map(e=>e.trackId)
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {defaultGenres} from '../../../frontend/src/extensions/shared/catalog/genre.js'
import {albumFields as fields,trackFields} from '../../../frontend/src/features/metadata/metadata-fields.js'
import {metadataFields} from '../../../frontend/src/extensions/shared/catalog/fields.js'
import {loadExtensions,registeredActions} from '../../../frontend/src/extensions/registry.js'
import {extensionEntries} from '../fixtures/extension-fixture.mjs'
await loadExtensions(await extensionEntries())

const root='../../../frontend/src/'
const read=file=>readFile(new URL(root+file,import.meta.url),'utf8')
const ref=value=>({value}),computed=fn=>({get value(){return typeof fn==='function'?fn():fn.get()},set value(value){fn.set(value)}})
const script=text=>text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
const trackDraftFactory=(await read('features/metadata/track-metadata-draft.js')).replace(/^import .*\n/gm,'').replace('export function','function')
const productFacts=await read('extensions/shared/catalog/ProductFacts.vue')
const {catalogAudioSpec}=new Function('defineProps','ProductMatch',script(productFacts)+'\nreturn {catalogAudioSpec}')(()=>{},ProductMatch)
const confirmationSource=await read('extensions/shared/catalog/isrc-confirmation.js')
const useIsrcConfirmation=new Function('ref',confirmationSource.replace(/^import .*\n/gm,'').replace('export function','function')+'\nreturn useIsrcConfirmation')(ref)
const providerConfigs=await Promise.all(['apple','mora','qobuz'].map(async id=>JSON.parse(await readFile(new URL(`../../../backend/extensions/catalog/providers/${id}.json`,import.meta.url),'utf8'))))
const details=providerConfigs.map(p=>({id:p.id,label:p.label,enabled:true,supportsField:true,...p.presentation}))
import qobuzSettingsDeclaration from '../../../frontend/src/extensions/shared/catalog/providers/qobuz/index.js'
function make(text,deps,names){deps={...trackValue,...trackDraft,metadataChanges,acceptedMetadataEdits,normalizeMetadataSources,ID:metadataID,NAME:metadataName,providerSettings:{qobuz:qobuzSettingsDeclaration},defineAsyncComponent:load=>load,metadataSourceLabel,Mount,SettingsAction,EditOperation,ReleaseType,releaseTypes,FieldStatus,MetadataAction,...editorResult,useIsrcConfirmation,defaultGenres,fields,albumFields:fields,trackFields,metadataFields,computed,onMounted:()=>{},...deps};if(deps.dispatch){const call=deps.dispatch;deps.dispatch=async(...args)=>{const r=wireFixture(await call(...args));if(r&&args[1]==='metadata.context'&&!r.providerDetails)return {...r,providerDetails:details,preferredProvider:r.preferredProvider??r.providers?.[0]};if(r&&args[1]==='settings.get'&&!r.providerDetails)return {...r,providerDetails:details};return r}};if(text.includes('const batchActions=')&&deps.useExtensions){const use=deps.useExtensions;deps.useExtensions=()=>{const host=use();if(!host)return host;return {...host,invoke:host.invoke||((action,context,signal)=>action.execute(context,{call:(name,params)=>deps.dispatch(action.extensionId,name,params,signal),request:host.request||((mount,ctx)=>mount===Mount.ALBUM_META_IDENTIFIERS?new Promise(resolve=>host.open(host.actions(mount)[0],ctx,resolve)):Promise.resolve(true))}))}}}if(deps.api){const call=deps.api;deps.api=async(...args)=>{const result=await call(...args);if(args[1]==='GET'&&Array.isArray(result))return result.map(t=>{if(t.saved_track_meta)return t;const sources=Object.fromEntries(Object.entries(t.track_meta?.sources||{}).filter(([,v])=>v!=='tag'));return {...t,saved_track_meta:{sources,meta:Object.fromEntries(Object.keys(sources).map(k=>[k,t.track_meta.meta[k]]))}}});return result}};if(text.includes('const send=props.request')){const props=deps.defineProps;deps.defineProps=()=>{const input=props();return {...input,request:input.request||((action,params,signal)=>deps.dispatch(input.context.field?'online_metadata_manager':'album_organizer',action,params,signal))}}}const editor=text.includes('const batchActions=');const vm=new Function(...Object.keys(deps),(editor?trackDraftFactory+'\n':'')+script(text)+'\nreturn {'+names+(editor&&!names.split(',').includes('editorSession')?',editorSession':'')+'}')(...Object.values(deps));if(editor)fixtureCommitters.set(vm.editorSession,(payload,signal)=>deps.api('/extensions/dispatch','POST',{extension:'online_metadata_manager',action:MetadataAction.SAVE,params:{...payload}},signal));return vm}

test('metadata editor uses existing mounts, applies one field, edits source and saves explicitly',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),calls=[],events=[],opened=[];let dispose
 const extensions={actions:mount=>registeredActions(['online_metadata_manager'],mount),open:(...args)=>opened.push(args),active:ref(null),close(){}}
 const vm=make(text,{ref,computed,onBeforeUnmount:fn=>dispose=fn,defineProps:()=>({album:{album_id:'a',album:'Album',source:'mora',date:'1990',album_meta:{meta:{},sources:{}}}}),defineEmits:()=> (...args)=>events.push(args),useExtensions:()=>extensions,api:async(...args)=>{calls.push(args);return args[2]}},'draft,sources,actions,edit,fetchField,save')
 assert.deepEqual(vm.draft.value,{});assert.equal(vm.actions.value.description.length,1);assert.equal(vm.actions.value.release_date.length,1);assert.equal(vm.actions.value.copyright.length,1)
 vm.fetchField('description',vm.actions.value.description[0]);const [action,context,accept]=opened[0];assert.equal(context.albumId,'a');assert.equal(context.field,'description')
 const data={meta:{description:'Introduction',release_date:'2025-11-21',copyright:'℗ 2025 Label'},raw:'raw'};catalogSession(context.editorSession).candidates.mora=data
 acceptFixture(opened[0],{source:'mora',meta:data.meta});assert.deepEqual(vm.draft.value,{description:'Introduction'});assert.equal(calls.length,0)
 vm.fetchField('release_date',vm.actions.value.release_date[0]);assert.equal(catalogSession(opened[1][1].editorSession).candidates.mora,data)
 acceptFixture(opened[1],{source:'mora',meta:data.meta});assert.deepEqual(vm.draft.value,{description:'Introduction',release_date:'2025-11-21'})
 vm.fetchField('copyright',vm.actions.value.copyright[0]);assert.equal(catalogSession(opened[2][1].editorSession).candidates.mora,data);acceptFixture(opened[2],{source:'apple',meta:{}});assert.equal(vm.draft.value.copyright,undefined);acceptFixture(opened[2],{source:'mora',meta:data.meta});assert.equal(vm.draft.value.copyright,'℗ 2025 Label');assert.equal(vm.sources.value.copyright,'mora');
 vm.edit('release_date','2025-11-22');assert.equal(vm.sources.value.release_date,'mora');await vm.save()
 assert.deepEqual(calls[0].slice(0,3),['/albums/a/meta','PUT',{meta:{description:'Introduction',release_date:'2025-11-22',copyright:'℗ 2025 Label'},sources:{description:'mora',release_date:'mora',copyright:'mora'},remove:[]}]);assert.equal(events[0][0],'saved')
 dispose();acceptFixture(opened[0],{source:'apple',meta:{description:'late'}});assert.equal(vm.draft.value.description,'Introduction')
 assert.deepEqual(registeredActions([],'album.meta.field'),[])
})

test('MetadataPanel retains whole response even when requested field missing and cancel; no raw payload sent to backend',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[],cache={}
 const apple={url:'https://music.apple.com/jp/album/a/1',meta:{release_date:'2025-11-21'},raw:'large raw',format:'json'}
 function panel(field){let mount,dispose;const context={albumId:'a',field,source:'apple',editorSession:sessionWithCandidates(cache)};const vm=make(text,{ref,computed,onMounted:fn=>mount=fn,onBeforeUnmount:fn=>dispose=fn,nextTick:async()=>{},defineProps:()=>({context}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'Artist',album:'Album',providers:['apple']}:apple}},'candidateField,metadata,fetchMetadata,acceptField');return {vm,mount,dispose}}
 const first=panel('description');await first.mount();await first.vm.fetchMetadata(apple.url);assert.equal(first.vm.candidateField.value,'');first.vm.acceptField();assert.equal(events.some(x=>x[0]==='result'),false);first.dispose();assert.equal(cache.apple.raw,'large raw')
 const second=panel('release_date');await second.mount();assert.equal(second.vm.candidateField.value,'2025-11-21');second.vm.acceptField();assert.equal(setEdits(events.at(-1)[1])[0].value,'2025-11-21');assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,1);assert.ok(calls.every(x=>!('editorSession' in x.params)));second.dispose()
})

test('Qobuz exact local ID loads once, returns selected field and reuses whole response',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),cache={},calls=[],events=[]
 const data={url:'https://play.qobuz.com/album/n41jgqoxa3swa',meta:{description:'紹介\n\n©Copyright CD Journal',release_date:'2021-10-13',copyright:'(P) 2021 Sony Music Labels Inc.'},raw:'{}',format:'json',cacheOrigin:'history'}
 function panel(field){let mount,dispose;const vm=make(text,{ref,computed,onMounted:fn=>mount=fn,onBeforeUnmount:fn=>dispose=fn,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',source:'Qobuz',field,editorSession:sessionWithCandidates(cache)}}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,params)=>{calls.push({ext,action,params});return action==='metadata.context'?{artist:'TK',album:'egomaniac feedback',native:{qobuzId:'n41jgqoxa3swa'},providers:field==='copyright'?['apple']:['qobuz']}:data}},'provider,candidateField,acceptField,fetchMetadata,metadata');return {vm,mount,dispose}}
 const a=panel('description');await a.mount();assert.equal(a.vm.provider.value,'qobuz');assert.equal(a.vm.candidateField.value,data.meta.description);a.vm.acceptField();assert.equal(setEdits(events.at(-1)[1])[0].source,'qobuz');a.dispose()
 const b=panel('release_date');await b.mount();assert.equal(b.vm.candidateField.value,'2021-10-13');b.vm.acceptField();assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,1);assert.ok(calls.every(x=>x.ext==='online_metadata_manager'));await b.vm.fetchMetadata(data.url,true);assert.equal(calls.at(-1).params.refresh,true);b.dispose();const c=panel('copyright');await c.mount();assert.equal(c.vm.provider.value,'apple');assert.equal(c.vm.candidateField.value,'');await c.vm.fetchMetadata('123');assert.equal(c.vm.candidateField.value,data.meta.copyright);c.vm.acceptField();assert.equal(setEdits(events.at(-1)[1])[0].value,data.meta.copyright);assert.equal(setEdits(events.at(-1)[1])[0].source,'apple');assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,3);c.dispose()
})


test('Genre editor delegates provider policy, receives arrays and preserves corrected source',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),opened=[],calls=[]
 const extensions={actions:mount=>registeredActions(['online_metadata_manager'],mount),open:(...args)=>opened.push(args)}
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',source:'Qobuz',album_meta:{meta:{copyright:'© Label'},sources:{copyright:'qobuz'}}}}),defineEmits:()=>()=>{},useExtensions:()=>extensions,api:async(...args)=>{calls.push(args);return args[2]}},'draft,sources,actions,edit,fetchField,save')
 assert.equal(vm.actions.value.genre.length,1)
 vm.fetchField('genre',vm.actions.value.genre[0]);assert.equal(opened[0][1].selectedProvider,undefined)
 acceptFixture(opened[0],{source:'qobuz',meta:{genre:['Rock'],copyright:'other'}})
 assert.deepEqual(vm.draft.value,{genre:['Rock'],copyright:'© Label'});assert.equal(vm.sources.value.genre,'qobuz')
 vm.fetchField('genre',vm.actions.value.genre[0]);assert.equal(opened[1][1].selectedProvider,undefined)
 acceptFixture(opened[1],{source:'apple',meta:{genre:[]}});assert.deepEqual(vm.draft.value.genre,['Rock'])
 vm.edit('genre',['J-Pop','EDM']);assert.equal(vm.sources.value.genre,'qobuz');await vm.save();assert.deepEqual(calls[0][2].meta.genre,['J-Pop','EDM'])
 assert.deepEqual(registeredActions([],'album.meta.genre'),[])
})

test('Genre selection reuses Japanese response with one localized lookup, defaults to first meaningful category and only returns selected names',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[];let mount,dispose
 const raw={url:'https://music.apple.com/jp/album/a/1',meta:{description:'日本語'},requestedField:'description',albumFieldResults:{genre:{status:'unavailable'}},raw:'raw'},cache={apple:raw}
 const localized={...raw,requestedField:'genre',albumFieldResults:{genre:{status:'available'}},meta:{...raw.meta,genre:['Music','J-Pop','Anime']}}
 const vm=make(text,{ref,computed,onMounted:fn=>mount=fn,onBeforeUnmount:fn=>dispose=fn,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'genre',source:'Qobuz',editorSession:sessionWithCandidates(cache)}}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'Artist',album:'Album',providers:['apple','qobuz']}:localized}},'provider,candidateField,acceptField,toggleGenre,switchProvider,setMetadata')
 await mount();assert.equal(vm.provider.value,'apple');assert.deepEqual(vm.candidateField.value,['J-Pop']);assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,1)
 vm.toggleGenre('Anime',true);vm.acceptField();assert.deepEqual(setEdits(events.at(-1)[1])[0].value,['J-Pop','Anime']);assert.deepEqual(cache.apple.meta.genre,['Music','J-Pop','Anime'])
 vm.toggleGenre('Anime',false);vm.toggleGenre('J-Pop',false);assert.equal(vm.candidateField.value,'');const count=events.length;vm.acceptField();assert.equal(events.length,count)
 await vm.switchProvider('qobuz');vm.setMetadata({meta:{copyright:'© Label'}});assert.equal(vm.candidateField.value,'')
 await vm.switchProvider('apple');assert.deepEqual(vm.candidateField.value,['J-Pop']);assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,1);dispose()
})

test('ISRC editor loads complete album independently, overwrites existing values by default, clears editor values and saves dirty rows atomically',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),calls=[],events=[],opened=[]
 const extensions={actions:mount=>registeredActions(['online_metadata_manager'],mount),open:(...args)=>opened.push(args),active:ref(null),close(){}}
 const rows=[{id:'a',title:'A',track_meta:{meta:{isrc:['JPABC2512345']},sources:{isrc:'apple'}},tag_meta:{isrc:['JPABC2512345']}},{id:'b',title:'B',track_meta:{meta:{},sources:{}},tag_meta:{isrc:[]}},{id:'c',title:'C',track_meta:{meta:{isrc:[]},sources:{isrc:'manual'}},tag_meta:{isrc:['Original']}},{id:'d',title:'D',track_meta:{meta:{isrc:['Saved'],lyricist:['Writer']},sources:{isrc:'mora',lyricist:'mora'}}},{id:'e',title:'E',track_meta:{meta:{isrc:['Keep unmatched']},sources:{isrc:'manual'}}},{id:'f',title:'F',track_meta:{meta:{isrc:['Keep empty']},sources:{isrc:'manual'}}}]
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album:'Album',source:'Qobuz',album_meta:{meta:{genre:['Rock']},sources:{genre:'apple'}}}}),defineEmits:()=> (...args)=>events.push(args),useExtensions:()=>extensions,api:async(...args)=>{calls.push(args);return args[1]==='GET'?rows:args[2]}},'trackRows,loadTracks,trackActions,fetchTrackField,trackChanges,resetTrack,editTrack,trackValues,save,switchTab,switchTrackField,trackField,currentField')
 await vm.loadTracks();await vm.loadTracks();assert.equal(calls.length,1);assert.equal(vm.trackRows.value.length,6)
 assert.equal(vm.trackField.value,'release_date');assert.equal(vm.currentField.value.action,'track_release_date');vm.switchTrackField('isrc');vm.fetchTrackField(vm.trackActions.value[0]);assert.equal(opened[0][1].selectedProvider,undefined)
 assert.deepEqual(vm.trackValues(vm.trackRows.value[0],'isrc'),['JPABC2512345']);assert.deepEqual(vm.trackValues(vm.trackRows.value[2],'isrc'),[])
 const result={source:'apple',trackCredits:rows.slice(0,4).map(r=>({id:r.id,matched:true,isrc:['USABC2512345']})),missingTrackIds:['e','f']}
 acceptFixture(opened[0],result);assert.equal(vm.trackChanges.value.length,6);for(const row of vm.trackRows.value.slice(0,4))assert.deepEqual(vm.trackValues(row,'isrc'),['USABC2512345']);assert.deepEqual(vm.trackValues(vm.trackRows.value[4],'isrc'),[]);assert.deepEqual(vm.trackValues(vm.trackRows.value[5],'isrc'),[]);assert.deepEqual(vm.trackRows.value[3].meta.lyricist,['Writer']);assert.equal(calls.length,1)
 assert.doesNotMatch(text,/replaceExisting|覆盖已有值|覆盖所有值/)
 vm.resetTrack(vm.trackRows.value[0],'isrc');vm.editTrack(vm.trackRows.value[2],'isrc',['USXYZ2512345']);await vm.save()
 assert.deepEqual(calls[1][2],{meta:{},sources:{},remove:[],track_changes:[{id:'a',meta:{},sources:{},remove:['isrc']},{id:'b',meta:{isrc:['USABC2512345']},sources:{isrc:'apple'},remove:[]},{id:'c',meta:{isrc:['USXYZ2512345']},sources:{isrc:'apple'},remove:[]},{id:'d',meta:{isrc:['USABC2512345']},sources:{isrc:'apple'},remove:[]},{id:'e',meta:{isrc:[]},sources:{isrc:'custom'},remove:[]},{id:'f',meta:{isrc:[]},sources:{isrc:'custom'},remove:[]}]})
 assert.equal(events[0][0],'saved')
 assert.match(text,/width:min\(720px,calc\(100vw - 32px\)\)/)
})

test('ISRC panel uses configured mora, reuses full cache, selects matched nonempty ISRC fields only',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[];let mount,dispose
 const data={url:'123',raw:'raw',meta:{genre:['Rock']},trackCredits:[{id:'a',matched:true,isrc:['A']},{id:'b',matched:false,isrc:[]},{id:'c',matched:true,isrc:['澤野弘之']},{id:'d',matched:true,isrc:[],fieldResult:{status:'missing'}},{id:'e',matched:false,isrc:['Not matched']}]}
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'isrc',source:'Qobuz',editorSession:sessionWithCandidates({mora:{url:'123',raw:'raw',meta:{genre:['Rock']}}})}}),defineEmits:()=> (...a)=>events.push(a),dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'Artist',album:'Album',providers:['mora']}:data}},'provider,selectedTracks,acceptField,candidateField')
 await mount();assert.equal(vm.provider.value,'mora');assert.deepEqual(vm.selectedTracks.value,['a','c']);assert.equal(calls.filter(x=>x.action==='metadata.fetch').length,1)
 vm.selectedTracks.value=['a'];vm.acceptField();assert.deepEqual(setEdits(events.at(-1)[1]).map(t=>t.trackId),[data.trackCredits[0].id]);assert.deepEqual(clearIds(events.at(-1)[1]),['d']);dispose()
})

test('linked catalog identities reload automatically in a new dialog, no search and Apple copyright default',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[];let mount,dispose
 const links={apple:'123',mora:'https://mora.jp/package/label/id/',qobuz:'n41jgqoxa3swa'}
 const data={url:'https://music.apple.com/jp/album/a/123',meta:{copyright:'℗ Label'},cacheOrigin:'cache'}
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'copyright',source:'Qobuz',selectedProvider:'qobuz'}}),defineEmits:()=> (...a)=>events.push(a),dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'Artist',album:'Album',links,providers:['apple','mora']}:data}},'provider,candidateField,acceptField,switchProvider')
 await mount();assert.equal(vm.provider.value,'apple');assert.equal(calls.at(-1).params.url,'123');assert.equal(vm.candidateField.value,'℗ Label');vm.acceptField();assert.equal(events.at(-1)[1].links.apple,data.url)
 await vm.switchProvider('mora');assert.equal(calls.at(-1).params.url,links.mora);assert.ok(calls.every(c=>c.action!=='metadata.search'));dispose()
})

test('confirmed product link is saved in same request; pending Token input is committed before save',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),calls=[],opened=[]
 const extensions={actions:mount=>registeredActions(['online_metadata_manager'],mount),open:(...a)=>opened.push(a)}
 const rows=[{id:'a',title:'Song',track_meta:{meta:{genre:['A; B']},sources:{genre:'tag'}}}]
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'album',album:'Album'}}),defineEmits:()=>()=>{},useExtensions:()=>extensions,api:async(...a)=>{calls.push(a);return a[1]==='GET'?rows:a[2]}},'actions,fetchField,loadTracks,trackRows,setTokenEditor,editTrack,save')
 await vm.loadTracks();vm.fetchField('copyright',vm.actions.value.copyright[0]);acceptFixture(opened[0],{source:'apple',productRef:'123',meta:{copyright:'℗ Label'}})
 vm.setTokenEditor('a',{commit:()=>vm.editTrack(vm.trackRows.value[0],'genre',['A; B','C & D'])});await vm.save()
 assert.deepEqual(calls.at(-1)[2].params.links,{apple:'123'});assert.deepEqual(calls.at(-1)[2].params.track_changes[0].meta.genre,['A; B','C & D'])
 assert.match(text,/<UiTokenInput/);assert.doesNotMatch(text,/rows="2"/);assert.match(text,/align-items:center/)
})

test('Token input preserves punctuation, commits on Enter, ignores IME confirmation, edits and removes independently',async()=>{
 const text=await read('shared/ui/UiTokenInput.vue'),props={modelValue:['A; B'],label:'Composer'},events=[]
 const vm=make(text,{ref,nextTick:async()=>{},defineProps:()=>props,defineEmits:()=> (name,value)=>{events.push(value);props.modelValue=value},defineExpose:()=>{}},'draft,commit,edit,remove,onKey')
 vm.draft.value='C & D';vm.onKey({key:'Enter',isComposing:true});assert.equal(events.length,0)
 vm.onKey({key:'Enter',preventDefault(){}});assert.deepEqual(props.modelValue,['A; B','C & D'])
 await vm.edit(0);vm.draft.value='X, Y; Z';vm.commit();assert.deepEqual(props.modelValue,['X, Y; Z','C & D'])
 vm.remove(1);assert.deepEqual(props.modelValue,['X, Y; Z']);vm.draft.value='another';vm.commit();assert.deepEqual(props.modelValue,['X, Y; Z','another'])
})


test('track metadata field switching preserves other saved values and resets only the selected field',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),calls=[],opened=[]
 const extensions={actions:mount=>registeredActions(['online_metadata_manager'],mount),open:(...a)=>opened.push(a)}
 const rows=[{id:'a',title:'Song',track_meta:{meta:{composer:['Existing'],genre:['Rock'],isrc:['Old writer']},sources:{composer:'mora',genre:'apple',isrc:'manual'}},tag_meta:{composer:['Tag']}},{id:'b',title:'B',track_meta:{meta:{composer:['Tag B']},sources:{composer:'tag'}},tag_meta:{composer:['Tag B']}}]
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'album',album:'Album'}}),defineEmits:()=>()=>{},useExtensions:()=>extensions,api:async(...a)=>{calls.push(a);return a[1]==='GET'?rows:a[2]}},'loadTracks,trackRows,trackActions,switchTrackField,fetchTrackField,editTrack,resetTrack,trackValues,trackSource,trackChanges,setTokenEditor,save')
 await vm.loadTracks();vm.switchTrackField('isrc');vm.fetchTrackField(vm.trackActions.value[0]);assert.equal(opened[0][1].selectedProvider,undefined);assert.equal(opened[0][1].field,'isrc')
 acceptFixture(opened[0],{source:'mora',productRef:'mora-url',trackCredits:[{id:'a',matched:true,isrc:['USABC2512345']},{id:'b',matched:false,isrc:['X']}]})
 assert.deepEqual(vm.trackValues(vm.trackRows.value[0],'isrc'),['USABC2512345']);vm.setTokenEditor('a',{commit:()=>vm.editTrack(vm.trackRows.value[0],'isrc',['USXYZ2512345'])});vm.switchTrackField('genre');vm.setTokenEditor('a',null)
 vm.fetchTrackField(vm.trackActions.value[0]);assert.equal(opened[1][1].selectedProvider,undefined);assert.equal(opened[1][1].field,'track_genre')
 acceptFixture(opened[1],{source:'apple',trackCredits:[{id:'a',matched:true,genre:['J-Pop']},{id:'b',matched:true,genre:['Anime']}]})
 assert.deepEqual(vm.trackValues(vm.trackRows.value[0],'genre'),['J-Pop']);assert.deepEqual(vm.trackValues(vm.trackRows.value[1],'genre'),['Anime'])
 vm.resetTrack(vm.trackRows.value[0],'genre');await vm.save()
 assert.deepEqual(calls.at(-1)[2].params.track_changes,[{id:'a',meta:{isrc:['USXYZ2512345']},sources:{isrc:'mora'},remove:['genre']},{id:'b',meta:{genre:['Anime']},sources:{genre:'apple'},remove:[]}]);assert.equal(vm.trackSource(vm.trackRows.value[1],'composer'),'')
})

test('new track metadata panels use fixed providers and recompute candidates from a different cached field',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue')
 for(const [field,key,source,other] of [['isrc','isrc','mora','apple'],['track_genre','genre','apple','mora']]){
  const calls=[],events=[];let mount,dispose
  const cache={[source]:{url:'123',trackField:'composer',trackCredits:[{id:'a',matched:true,composer:['X']}]}}
  const data={url:'123',trackField:field,trackCredits:[{id:'a',matched:true,[key]:['A']},{id:'b',matched:true,[key]:[]},{id:'c',matched:false,[key]:['X']}]}
  const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field,selectedProvider:other,editorSession:sessionWithCandidates(cache)}}),defineEmits:()=> (...a)=>events.push(a),dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'Artist',album:'Album',providers:[source]}:data}},'provider,selectedTracks,acceptField,switchProvider')
  await mount();assert.equal(vm.provider.value,source);assert.equal(calls.filter(c=>c.action==='metadata.fetch').length,1);assert.deepEqual(vm.selectedTracks.value,['a']);await vm.switchProvider(other);assert.equal(vm.provider.value,source)
  vm.acceptField();assert.deepEqual(setEdits(events.at(-1)[1]).map(t=>t.trackId),[data.trackCredits[0].id]);dispose()
 }
})


test('Track Genre shares Album Genre defaults, allows all raw categories and batch or individual selection without changing cached candidates',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),events=[];let mount,dispose
 const rows=[{id:'a',matched:true,genre:['J-Pop','Music','Anime']},{id:'b',matched:true,genre:['Rock','Music']},{id:'c',matched:true,genre:['Music']},{id:'d',matched:false,genre:['Anime']},{id:'e',matched:true,genre:[],fieldResult:{status:'missing'}}]
 const data={url:'123',trackField:'track_genre',trackCredits:rows},cache={apple:data}
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'track_genre',editorSession:sessionWithCandidates(cache)}}),defineEmits:()=> (...a)=>events.push(a),dispatch:async()=>({artist:'Artist',album:'Album',providers:['apple']})},'selectedTracks,selectedCredits,candidateField,acceptField,trackGenreSelection,toggleTrackGenre,toggleBatchGenre,batchGenres,batchGenreState,setMetadata')
 await mount();assert.deepEqual(vm.batchGenres.value,['J-Pop','Music','Anime','Rock']);assert.deepEqual(vm.selectedCredits.value.map(t=>t.genre),[['J-Pop'],['Rock']]);assert.equal(vm.candidateField.value,3)
 vm.toggleBatchGenre('Anime',true);assert.deepEqual(vm.trackGenreSelection(rows[0]),['J-Pop','Anime']);assert.deepEqual(vm.trackGenreSelection(rows[1]),['Rock']);assert.deepEqual(vm.trackGenreSelection(rows[3]),[])
 vm.toggleTrackGenre(rows[0],'Music',true);assert.deepEqual(vm.batchGenreState('Music'),{checked:false,mixed:true})
 vm.toggleBatchGenre('Music',true);assert.deepEqual(vm.batchGenreState('Music'),{checked:true,mixed:false});assert.deepEqual(vm.trackGenreSelection(rows[2]),['Music'])
 vm.selectedTracks.value=['a','c'];vm.acceptField();assert.deepEqual(setEdits(events.at(-1)[1]).map(t=>[t.trackId,t.value]),[['a',['J-Pop','Music','Anime']],['c',['Music']]])
 vm.toggleBatchGenre('Music',false);vm.toggleBatchGenre('Anime',false);vm.toggleBatchGenre('J-Pop',false);assert.equal(vm.candidateField.value,1);vm.acceptField();assert.deepEqual(setEdits(events.at(-1)[1]),[]);assert.deepEqual(clearIds(events.at(-1)[1]),['e'])
 assert.deepEqual(cache.apple.trackCredits.map(t=>t.genre),[['J-Pop','Music','Anime'],['Rock','Music'],['Music'],['Anime'],[]]);vm.setMetadata(wireFixture(data));assert.deepEqual(vm.trackGenreSelection(rows[0]),['J-Pop']);dispose()
})


test('track preview uses disc prefixes only for multidisc releases',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue');let mount,dispose
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'track_genre'}}),defineEmits:()=>()=>{},dispatch:async()=>({artist:'Artist',album:'Album',providers:['apple','mora','qobuz','ototoy']})},'setMetadata,multiDisc,trackNumber')
 vm.setMetadata({trackCredits:[{id:'a',disc:1,track:1},{id:'b',disc:1,track:10}]});assert.equal(vm.multiDisc.value,false);assert.equal(vm.trackNumber({disc:1,track:10}),'10')
 vm.setMetadata({trackCredits:[{id:'a',disc:1,track:1},{id:'b',disc:2,track:1}]});assert.equal(vm.multiDisc.value,true);assert.equal(vm.trackNumber({disc:2,track:1}),'2-1')
 dispose()
})

test('manual lookup never falls back on a missing field or connection failure',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue')
 for(const broken of [false,true]){
  const calls=[];let mount,dispose
  const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'description'}}),defineEmits:()=>()=>{},dispatch:async(ext,action,params)=>{
   calls.push({ext,action,params});if(action==='metadata.context')return {artist:'A',album:'B',providers:['apple','mora','qobuz','ototoy'],links:{qobuz:'qid',apple:'123'}}
   if(params.provider==='qobuz'){if(broken)throw Error('offline');return {url:'qid',meta:{}}}return {url:'123',meta:{description:'Apple intro'}}
  }},'provider,candidateField,error')
  await mount();assert.deepEqual(calls.filter(c=>c.action==='metadata.fetch').map(c=>c.params.provider),['qobuz']);assert.equal(vm.provider.value,'qobuz');assert.equal(vm.candidateField.value,'');assert.equal(vm.error.value,broken?'offline':'');dispose()
 }
})

test('explicit association changes clear only affected draft links while preserving edited fields',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),opened=[],calls=[],events=[]
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album:'Album'}}),defineEmits:()=> (...args)=>events.push(args),useExtensions:()=>({actions:mount=>registeredActions(['online_metadata_manager'],mount),open:(...args)=>opened.push(args)}),api:async(...args)=>{calls.push(args);return args[2]}},'associationActions,editAssociation,save,editorSession,applyEdits,draft,error')
 const old='https://mora.jp/package/old/id/',replacement='https://mora.jp/package/new/id/'
 vm.applyEdits(stageFixture(vm.editorSession,singleEditorResult('description','mora',old,'Intro')),'album')
 vm.applyEdits(stageFixture(vm.editorSession,singleEditorResult('copyright','apple','123','Rights')),'album')
 vm.editAssociation(vm.associationActions.value[0]);editorResult.committedAssociation(vm.editorSession,{mora:replacement},{mora:{url:replacement}});assert.equal(calls.length,0);assert.deepEqual(catalogSession(vm.editorSession).links,{apple:'123'})
 assert.deepEqual(events,[]);assert.deepEqual(vm.draft.value,{description:'Intro',copyright:'Rights'})
 await vm.save();assert.deepEqual(calls[0][2].params.links,{apple:'123'})
 // Unlinking the remaining staged platform switches the outer save back to the standard API.
 vm.editAssociation(vm.associationActions.value[0]);editorResult.committedAssociation(vm.editorSession,{apple:null},{mora:{url:replacement}});assert.deepEqual(catalogSession(vm.editorSession).links,{})
 await vm.save();assert.equal(calls[1][0],'/albums/a/meta');assert.equal(calls[1][1],'PUT');assert.deepEqual(calls[1][2].meta,{description:'Intro',copyright:'Rights'});assert.equal('links' in calls[1][2],false)
})

test('association panel preserves fetched products across tabs and saves all changes atomically, including from an empty tab',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[];let mount,dispose,fail=false
 const links={apple:'123'},mora='https://mora.jp/package/label/id/',qobuz='q1',cache={mora:{url:'unconfirmed-outside-dialog'}}
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:'mora',preflightMissing:['mora'],editorSession:sessionWithCandidates(cache)}}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,params)=>{calls.push({action,params});if(action==='metadata.context')return {artist:'Artist',album:'Album',providers:['apple','mora','qobuz'],links:{...links}};if(action==='metadata.fetch')return {url:params.url,productRef:params.url,meta:{}};if(fail)throw new Error('offline');for(const [p,v] of Object.entries(params.links)){if(v===null)delete links[p];else links[p]=v}return {links:params.links,association:true}}},'fetchMetadata,acceptField,unlink,notice,error,savedLink,switchProvider,metadata,candidateField,associationChanges')
 await mount();assert.match(vm.notice.value,/按当前来源规范，先关联以下任一平台商品：mora/);assert.equal(calls.length,1)
 await vm.fetchMetadata(mora);await vm.switchProvider('qobuz');assert.equal(vm.metadata.value,null);assert.equal(vm.candidateField.value,true)
 await vm.fetchMetadata(qobuz);await vm.switchProvider('mora');assert.equal(vm.metadata.value.url,mora);assert.equal(calls.filter(c=>c.action==='metadata.fetch').length,2)
 await vm.switchProvider('apple');assert.equal(vm.metadata.value.url,'123');assert.deepEqual(vm.associationChanges.value,{mora,qobuz});assert.equal(calls.filter(c=>c.action==='metadata.associate').length,0);assert.equal(cache.mora.url,'unconfirmed-outside-dialog')
 fail=true;await vm.acceptField();assert.equal(vm.error.value,'offline');assert.equal(events.filter(e=>e[0]==='result').length,0);assert.deepEqual(links,{apple:'123'})
 fail=false;await vm.acceptField();assert.equal(calls.at(-1).action,'metadata.associate');assert.deepEqual(calls.at(-1).params.links,{mora,qobuz});assert.deepEqual(links,{apple:'123',mora,qobuz});assert.deepEqual(events.at(-1)[1].committedLinks,{mora,qobuz});dispose()
})

test('association confirmation can save while on an empty tab; cancel never saves and unlink only affects the selected platform',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[];let mount,dispose
 const mora='https://mora.jp/package/label/id/',links={apple:'123'}
 function panel(){return make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:'mora'}}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,params)=>{calls.push({action,params});if(action==='metadata.context')return {artist:'Artist',album:'Album',providers:['apple','mora','qobuz'],links:{...links}};if(action==='metadata.fetch')return {url:params.url,productRef:params.url,meta:{}};for(const [p,v] of Object.entries(params.links)){if(v===null)delete links[p];else links[p]=v}return {links:params.links,association:true}}},'fetchMetadata,switchProvider,acceptField,unlink,candidateField,metadata')}
 let vm=panel();await mount();await vm.fetchMetadata(mora);await vm.switchProvider('qobuz');assert.equal(vm.metadata.value,null);assert.equal(vm.candidateField.value,true);dispose();assert.deepEqual(links,{apple:'123'})
 vm=panel();await mount();await vm.fetchMetadata(mora);await vm.switchProvider('qobuz');await vm.acceptField();assert.deepEqual(links,{apple:'123',mora});dispose()
 vm=panel();await mount();await vm.unlink();assert.deepEqual(calls.at(-1).params.links,{mora:null});assert.deepEqual(links,{apple:'123'});dispose()
})

test('profile settings edit ordered sources and save the server contract',async()=>{
 const text=await read('extensions/online_metadata_manager/MetadataSettings.vue'),calls=[];let mount,dispose
 const defaults={album:{description:['qobuz','apple','mora']},track:{composer:['mora']}}
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,defineEmits:()=>()=>{},dispatch:async(id,action,params)=>{calls.push({id,action,params:structuredClone(params)});return {profile:params.profile||defaults,fieldProviders:{album:{description:['qobuz','apple','mora']},track:{composer:['apple','mora','qobuz']}},}}},'profile,move,remove,add,options,run')
 await mount();const providers=vm.profile.value.album.description;vm.move(providers,1,-1);vm.remove(providers,2);assert.deepEqual(providers,['apple','qobuz']);vm.add(providers,'mora');assert.deepEqual(providers,['apple','qobuz','mora']);assert.deepEqual(vm.options('track','composer').map(p=>p.value),['apple','qobuz']);await vm.run('settings.save',{profile:vm.profile.value});assert.deepEqual(calls.at(-1).params.profile.track.composer,['mora']);assert.equal(calls.at(-1).id,'online_metadata_manager');dispose()
})

 test('album editor keeps association beside page actions and commits pending Genre tokens before save',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),calls=[]
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album_meta:{meta:{genre:['Rock']},sources:{genre:'apple'}}}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:mount=>registeredActions(['online_metadata_manager'],mount)}),api:async(...args)=>{calls.push(args);return args[2]}},'setTokenEditor,edit,save,sources')
 vm.setTokenEditor('album-genre',{commit:()=>vm.edit('genre',['Rock','Anime'])});await vm.save()
 assert.deepEqual(calls[0][2].meta.genre,['Rock','Anime']);assert.equal(vm.sources.value.genre,'apple')
 assert.match(text,/<div class="album-meta-toolbar">\s*<UiTabs[^>]*\/>\s*<div class="album-meta-bulk-actions"><button v-for="a in associationActions"[^>]*class="btn album-meta-action"[^>]*><Link2 class="ic"\/>/)
 assert.doesNotMatch(text,/#header-actions/)
 assert.match(text,/class="album-meta-actions"[\s\S]*?class="album-source-select"[\s\S]*?class="btn album-meta-fetch"/)
 assert.match(text,/<UiTokenInput v-else-if="f.type==='genre'"/)
 assert.doesNotMatch(text,/textarea v-else-if="f.type==='genre'"/)
 })


test('album and track source pickers preserve saved source identities when registry unavailable',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),calls=[]
 const rows=[{id:'a',title:'Song',track_meta:{meta:{genre:['A'],isrc:['B']},sources:{genre:'official',isrc:'mora'}}},{id:'b',title:'Tag',saved_track_meta:{meta:{genre:['Tag']},sources:{genre:'tag'}},tag_meta:{genre:['Tag']}}]
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album_meta:{meta:{description:'Intro',copyright:'Label'},sources:{description:'unknown',copyright:'apple'}}}}),defineEmits:()=>()=>{},useExtensions:()=>null,api:async(...args)=>{calls.push(args);return args[1]==='GET'?rows:args[2]}},'sourceOptions,sourceValue,sourceLabel,sources,edit,editTrack,loadTracks,trackRows,trackSource,save')
 assert.deepEqual(vm.sourceOptions.value.map(x=>x.value),['unknown','apple','custom'])
 for(const v of ['official','unknown','manual'])assert.equal(vm.sourceValue(v),v);for(const v of ['',undefined])assert.equal(vm.sourceValue(v),'custom')
 assert.equal(vm.sourceLabel('tag'),'标签');assert.equal(vm.sourceLabel('unknown'),'unknown')
 assert.equal(vm.sources.value.description,'unknown');vm.edit('description','Corrected');assert.equal(vm.sources.value.description,'unknown')
 vm.edit('copyright','Corrected label');assert.equal(vm.sources.value.copyright,'apple');vm.edit('release_date','2020-01-01');assert.equal(vm.sources.value.release_date,'custom')
 await vm.loadTracks();const [a,b]=vm.trackRows.value;assert.equal(a.sources.genre,'official');assert.equal(vm.trackSource(b,'genre'),'tag')
 vm.editTrack(a,'genre',['Corrected']);assert.equal(a.sources.genre,'official');vm.editTrack(a,'isrc',['Corrected']);assert.equal(a.sources.isrc,'mora');vm.editTrack(b,'genre',['New']);assert.equal(b.sources.genre,'custom')
 await vm.save();assert.equal(calls.at(-1)[2].track_changes[0].sources.genre,'official')
 assert.match(text,/:options=\"fieldSourceOptions\(sources\[f.key\],'album',f.key\)\"/);assert.match(text,/:options=\"fieldSourceOptions\(t.sources\[trackField\],'track',trackField,t.id\)\"/)
})

test('one-click acquisition applies only the requested album or track draft with partial failures and no save',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),calls=[],requests=[]
 const rows=[{id:'a',title:'Song A',track_meta:{meta:{isrc:['Old'],lyricist:['Keep']},sources:{isrc:'custom',lyricist:'custom'}}},{id:'b',title:'Song B',track_meta:{meta:{genre:['Keep']},sources:{genre:'apple'}}}]
 const result={results:{description:{source:'qobuz',productRef:'q1',meta:{description:'Intro'}},genre:{source:'apple',productRef:'123',meta:{genre:['J-Pop','Music','Anime']}},isrc:{source:'mora',productRef:'https://mora.jp/package/123/a/',trackCredits:[{id:'a',matched:true,isrc:['New']},{id:'b',matched:false,isrc:[]}]},lyricist:{source:'mora',productRef:'https://mora.jp/package/123/a/',trackCredits:[{id:'a',matched:true,lyricist:[]},{id:'b',matched:true,lyricist:['Writer']}]},track_genre:{source:'apple',productRef:'123',trackCredits:[{id:'a',matched:true,genre:['Rock','Music']},{id:'b',matched:true,genre:['Music']}] }},missing:{copyright:'offline',release_date:'apple：未关联平台商品'}}
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album_meta:{meta:{copyright:'Keep copyright'},sources:{copyright:'qobuz'}}}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:mount=>registeredActions(['online_metadata_manager'],mount)}),api:async(...args)=>{calls.push(args);return args[1]==='GET'?rows:args[2]},dispatch:async(...args)=>{requests.push(args);if(args[1]===MetadataAction.SAVE)return args[2];return result}},'fetchAll,draft,sources,trackRows,allMissing,allNotice,save,fetchingAll')
 await vm.fetchAll();assert.equal(requests.length,1);assert.equal(requests[0][1],'metadata.batch');assert.equal(requests[0][2].scope,'album');assert.equal(calls.length,0);assert.equal(vm.trackRows.value.length,0);assert.equal(vm.allNotice.value,'已填充 2/6 项专辑信息，未保存');assert.equal(vm.allMissing.value.length,4)
 await vm.fetchAll('track');assert.equal(requests[1][2].scope,'track');assert.equal(calls.length,1);assert.equal(calls[0][1],'GET')
 assert.deepEqual(vm.draft.value,{copyright:'Keep copyright',description:'Intro',genre:['J-Pop']});assert.equal(vm.sources.value.copyright,'qobuz')
 assert.deepEqual(vm.trackRows.value[0].meta,{isrc:['New'],lyricist:['Keep'],genre:['Rock']});assert.deepEqual(vm.trackRows.value[1].meta,{genre:['Keep'],lyricist:['Writer']})
 assert.equal(vm.allMissing.value.length,15);assert.ok(vm.allMissing.value.some(s=>s.includes('Song B')&&s.includes('未匹配')));assert.match(vm.allNotice.value,/未保存/);assert.equal(vm.fetchingAll.value,false)
 await vm.save();assert.equal(calls.length,1);assert.equal(requests.at(-1)[1],MetadataAction.SAVE);assert.equal(requests.at(-1)[2].track_changes.length,2);assert.equal(requests.at(-1)[2].links.apple,'123')
})


test('one-click preflight opens only when no products are linked and resumes after saving',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),opened=[],calls=[],requests=[];let associated=false
 const rows=[{id:'a',title:'A'},{id:'b',title:'B'}]
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album:'Album'}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:mount=>registeredActions(['online_metadata_manager'],mount),open:(...args)=>opened.push(args)}),api:async(...args)=>{calls.push(args);return rows},dispatch:async(...args)=>{requests.push(args);return associated?{results:{},missing:{}}:{results:{},missing:{},missingProviders:['mora','apple','qobuz']}}},'fetchAll,allMissing,allNotice,fetchingAll,associationActions,editAssociation')
 assert.equal(requests.length,0);assert.equal(opened.length,0);assert.doesNotMatch(text, /请先关联|仅获取已关联平台|v-if="missingProviders/)
 vm.editAssociation(vm.associationActions.value[0]);assert.equal(opened[0][1].preflightMissing,undefined)
 const pending=vm.fetchAll();await new Promise(setImmediate);assert.equal(calls.length,0);assert.equal(opened.length,2);assert.equal(opened[1][1].initialProvider,'mora');assert.deepEqual(opened[1][1].preflightMissing,['mora','apple','qobuz']);assert.equal(vm.fetchingAll.value,true)
 associated=true;acceptFixture(opened[1],{association:true,links:{mora:'https://mora.jp/package/123/a/'}})
 await pending;assert.equal(requests.length,2);assert.deepEqual(requests[1][2].pendingLinks,{});assert.equal(calls.length,0)
 assert.equal(vm.allMissing.value.length,6);assert.match(vm.allNotice.value,/0\/6 项专辑信息/)
 await vm.fetchAll();assert.equal(opened.length,2);assert.equal(requests.length,3);assert.equal(calls.length,0)
})

test('association dialog starts on the requested provider, not an unrelated cached candidate',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue');let mount,dispose;const calls=[]
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:'mora',editorSession:sessionWithCandidates({mora:{url:'stale'}})}}),defineEmits:()=>()=>{},dispatch:async(...args)=>{calls.push(args);return {artist:'Artist',album:'Album',providers:['apple','mora','qobuz'],links:{}}}},'provider,metadata')
 await mount();assert.equal(vm.provider.value,'mora');assert.equal(vm.metadata.value,null);assert.equal(calls.length,1);dispose()
})


test('saved mora association opens directly, persists across switches, and wins over an unconfirmed cached product',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[]
 const mora='https://mora.jp/package/43000188/AICL04124B00Z/',other='https://mora.jp/package/43000188/OTHER/'
 const cache={mora:{url:other,trackField:'composer',trackCredits:[{id:'a',matched:true,composer:['Wrong']}]}}
 function panel(field,context={}){let mount,dispose;const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field,source:'mora',editorSession:sessionWithCandidates(cache),...context}}),defineEmits:()=>()=>{},dispatch:async(ext,action,params)=>{calls.push({ext,action,params});return action==='metadata.context'?{artist:'TK',album:'egomaniac feedback',providers:field==='identifiers'?['apple','mora','qobuz']:['apple','mora','qobuz','ototoy'],links:{apple:'1588285495',mora}}:{url:params.url,productRef:params.url,meta:{},trackField:field,trackCredits:[{id:'a',matched:true,composer:['TK']}]}}},'provider,metadata,url,switchProvider,savedLink');return {vm,mount,dispose}}
 const a=panel('identifiers');await a.mount();assert.equal(a.vm.provider.value,'mora');assert.equal(a.vm.url.value,mora);assert.equal(a.vm.metadata.value.url,mora);assert.equal(a.vm.savedLink('mora'),mora)
 await a.vm.switchProvider('apple');await a.vm.switchProvider('mora');assert.equal(a.vm.metadata.value.url,mora);assert.equal(calls.at(-1).params.url,'1588285495');a.dispose()
 cache.mora={url:other,trackField:'composer',trackCredits:[{id:'a',matched:true,composer:['Wrong']}]}
 const b=panel('composer');await b.mount();assert.equal(b.vm.metadata.value.url,mora);assert.deepEqual(b.vm.metadata.value.trackCredits[0].composer,['TK']);b.dispose()
 const c=panel('identifiers',{initialProvider:'mora',pendingLinks:{mora:other}});await c.mount();assert.equal(c.vm.metadata.value.url,other);c.dispose()
 const d=panel('composer',{pendingLinks:{mora:null}});await d.mount();assert.equal(d.vm.metadata.value,null);assert.equal(d.vm.url.value,'');d.dispose()
 assert.ok(calls.every(x=>x.action!=='metadata.search'))
})


test('track-tab one-click only fills track fields and preserves scope when resuming after association',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),opened=[],calls=[],requests=[];let missing=true
 const rows=[{id:'a',title:'A'}]
 const result={results:{description:{source:'qobuz',meta:{description:'Unexpected'}},composer:{source:'mora',trackCredits:[{id:'a',matched:true,composer:['TK']}]},lyricist:{source:'mora',trackCredits:[{id:'a',matched:true,lyricist:['TK']}]},track_genre:{source:'apple',trackCredits:[{id:'a',matched:true,genre:['Rock','Music']}]}}}
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album_meta:{meta:{description:'Keep'},sources:{description:'custom'}}}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:mount=>registeredActions(['online_metadata_manager'],mount),open:(...args)=>opened.push(args)}),api:async(...args)=>{calls.push(args);return rows},dispatch:async(...args)=>{requests.push(args);return missing?{missingProviders:['mora','apple']}:result}},'fetchAll,switchTab,draft,sources,trackRows,allNotice,allMissing,fetchingAll')
 vm.switchTab('tracks');await new Promise(resolve=>setImmediate(resolve));assert.equal(requests.length,0)
 const pending=vm.fetchAll();await new Promise(setImmediate);assert.equal(requests[0][2].scope,'track');assert.deepEqual(opened[0][1].preflightMissing,['mora','apple'])
 acceptFixture(opened[0],{association:true,links:{qobuz:'q1'}});await pending;assert.equal(requests.length,1)
 const retry=vm.fetchAll();await new Promise(setImmediate)
 missing=false;acceptFixture(opened[1],{association:true,links:{mora:'https://mora.jp/package/123/CAT/'}});await retry;assert.equal(requests[2][2].scope,'track')
 assert.deepEqual(vm.draft.value,{description:'Keep'});assert.deepEqual(vm.sources.value,{description:'custom'});assert.deepEqual(vm.trackRows.value[0].meta,{composer:['TK'],lyricist:['TK'],genre:['Rock']});assert.equal(vm.allNotice.value,'已填充 3/9 项曲目信息，未保存');assert.equal(vm.allMissing.value.length,6);assert.ok(calls.every(c=>c[1]==='GET'))
 missing=false;vm.switchTab('album');await vm.fetchAll();assert.equal(requests[3][2].scope,'album');assert.deepEqual(vm.trackRows.value[0].meta,{composer:['TK'],lyricist:['TK'],genre:['Rock']})
})

test('raw tags never populate the ordinary editor draft or get saved by viewing',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),calls=[]
 const row={id:'a',title:'Song',tag_meta:{composer:['Tag composer'],isrc:['USABC2512345'],genre:['Rock']}}
 const vm=make(text,{ref,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a'}}),defineEmits:()=>()=>{},useExtensions:()=>null,api:async(...a)=>{calls.push(a);return a[1]==='GET'?[row]:a[2]}},'loadTracks,switchTab,switchTrackField,trackRows,trackValues,trackSource,editTrack,resetTrack,save')
 await vm.loadTracks();vm.switchTab('tracks');vm.switchTrackField('isrc');vm.switchTrackField('genre');vm.switchTab('album')
 const t=vm.trackRows.value[0]
 for(const key of Object.keys(row.tag_meta)){assert.deepEqual(vm.trackValues(t,key),[]);assert.equal(vm.trackSource(t,key),'')}
 await vm.save();assert.equal(calls.at(-1)[2].track_changes,undefined)
 vm.editTrack(t,'genre',[]);await vm.save()
 assert.deepEqual(calls.at(-1)[2].track_changes,[{id:'a',meta:{genre:[]},sources:{genre:'custom'},remove:[]}])
 vm.resetTrack(t,'genre');assert.deepEqual(vm.trackValues(t,'genre'),[])
})

test('track batch replaces valid fields, clears confirmed missing rows and preserves unavailable values without autosave',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),calls=[];let data
 const keys=['isrc','genre'],tag_meta={isrc:['USABC2512345'],genre:['Tag G']}
 const rows=['a','b','c','d'].map(id=>({id,title:id,tag_meta,saved_track_meta:{meta:id==='b'?{isrc:['USXYZ2512345'],genre:['Old G']}:tag_meta,sources:Object.fromEntries(keys.map(k=>[k,id==='b'?'custom':'tag']))}}))
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a'}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:mount=>registeredActions(['online_metadata_manager'],mount)}),api:async(...a)=>{calls.push(a);return a[1]==='GET'?rows:a[2]},dispatch:async()=>data},'loadTracks,trackRows,trackValues,trackSource,fetchAll,save,allMissing')
 await vm.loadTracks();const [a,b,c,d]=vm.trackRows.value;for(const key of keys)assert.deepEqual(vm.trackValues(a,key),tag_meta[key])
 data={results:Object.fromEntries(keys.map(key=>[key==='genre'?'track_genre':key,{source:key==='genre'?'apple':'mora',trackCredits:[{id:'a',matched:true,[key]:['Online']},{id:'b',matched:false,[key]:['Wrong']},{id:'c',matched:true,[key]:[],fieldResult:{status:'missing'}}]}]))}
 await vm.fetchAll('track');for(const key of keys){assert.deepEqual(vm.trackValues(a,key),['Online']);assert.deepEqual(vm.trackValues(b,key),rows[1].saved_track_meta.meta[key]);assert.deepEqual(vm.trackValues(c,key),[]);assert.deepEqual(vm.trackValues(d,key),tag_meta[key])}
 assert.equal(vm.allMissing.value.length,34);assert.ok(calls.every(c=>c[1]==='GET'))
 data={results:{},missing:{composer:'mora：未关联平台商品',lyricist:'mora：未关联平台商品',track_genre:'apple：获取失败'}};await vm.fetchAll('track');for(const key of keys){assert.deepEqual(vm.trackValues(a,key),['Online']);assert.deepEqual(vm.trackValues(b,key),rows[1].saved_track_meta.meta[key]);assert.deepEqual(vm.trackValues(c,key),[]);assert.deepEqual(vm.trackValues(d,key),tag_meta[key])}
 assert.equal(vm.allMissing.value.length,36);assert.ok(calls.every(c=>c[1]==='GET'));await vm.save();assert.equal(calls.at(-1)[1],'PUT');assert.deepEqual(calls.at(-1)[2].track_changes.map(t=>t.id),['a','c'])
})

test('single-field confirmations clear missing rows for every track field and preserve unchecked valid candidates',async()=>{
 const panel=await read('extensions/shared/catalog/MetadataPanel.vue'),editor=await read('features/metadata/components/AlbumMetaDialog.vue')
 for(const key of ['isrc','genre']){
  const events=[],opened=[];let dispose
  const field=key==='genre'?'track_genre':key,source=key==='genre'?'apple':'mora'
  const vm=make(panel,{ref,computed,onMounted:()=>{},onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field}}),defineEmits:()=> (...a)=>events.push(a),dispatch:async()=>{}},'provider,setMetadata,selectedTracks,candidateField,acceptField')
  vm.provider.value=source
  const credits=[{id:'a',matched:true,[key]:['Online']},{id:'b',matched:true,[key]:['Unchecked']},{id:'c',matched:true,[key]:[],fieldResult:{status:'missing'}},{id:'d',matched:false,[key]:[]}]
  vm.setMetadata(wireFixture({url:'product',trackCredits:credits}));vm.selectedTracks.value=['a'];assert.equal(vm.candidateField.value,2);vm.acceptField();const result=events.at(-1)[1];assert.deepEqual(clearIds(result),['c']);assert.deepEqual(setEdits(result).map(t=>t.trackId),['a'])
  const rows=credits.map(r=>({id:r.id,title:r.id,saved_track_meta:{meta:{[key]:['Tag']},sources:{[key]:'tag'}}}))
  const main=make(editor,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a'}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:()=>[],open:(...args)=>opened.push(args)}),api:async()=>rows},'loadTracks,switchTrackField,trackRows,trackValues,fetchTrackField,trackChanges')
  await main.loadTracks();main.switchTrackField(key);main.fetchTrackField({});opened[0][2](result);assert.deepEqual(main.trackRows.value.map(t=>main.trackValues(t,key)),[['Online'],['Tag'],[],['Tag']]);assert.deepEqual(main.trackChanges.value.map(t=>t.id),['a','c'])
  vm.setMetadata({url:'product',trackCredits:credits.map(r=>({...r,[key]:[],fieldResult:{status:r.matched?'missing':'unavailable'}}))});assert.equal(vm.candidateField.value,3);vm.acceptField();assert.deepEqual(setEdits(events.at(-1)[1]),[]);assert.deepEqual(clearIds(events.at(-1)[1]),['a','b','c']);dispose()
 }
})

test('explicit source tab stays selected when description is missing, including cached and refreshed products',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue')
 const links={qobuz:'qobuz-id',apple:'123',mora:'https://mora.jp/package/label/id/'}
 const responses={qobuz:{url:links.qobuz,meta:{description:'Description'}},apple:{url:links.apple,meta:{release_date:'2024-10-23'}},mora:{url:links.mora,meta:{}}}
 for(const cached of [false,true]){
  let mount,dispose;const calls=[],cache=cached?{apple:{...responses.apple,requestedRef:links.apple}}:{}
  const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'description',editorSession:sessionWithCandidates(cache)}}),defineEmits:()=>()=>{},dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'Artist',album:'Album',providers:['qobuz','apple','mora'],links}:responses[params.provider]}},'provider,metadata,candidateField,switchProvider,fetchMetadata,busy')
  try{
   await mount();assert.equal(vm.provider.value,'qobuz')
   const before=calls.length;await vm.switchProvider('apple');assert.equal(vm.provider.value,'apple');assert.equal(vm.metadata.value.url,links.apple);assert.equal(vm.candidateField.value,'');assert.equal(vm.busy.value,false)
   assert.deepEqual(calls.slice(before).map(c=>c.params.provider),cached?[]:['apple'])
   await vm.fetchMetadata(links.apple,true);assert.equal(vm.provider.value,'apple');assert.equal(calls.at(-1).params.provider,'apple')
   await vm.switchProvider('mora');assert.equal(vm.provider.value,'mora');await vm.switchProvider('apple');assert.equal(vm.provider.value,'apple');assert.equal(vm.metadata.value.url,links.apple)
  }finally{dispose()}
 }
})

test('manual field lookup retains its platform from initial load and across refreshes',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue');let mount,dispose;const calls=[]
 const links={qobuz:'qobuz-id',apple:'123',mora:'https://mora.jp/package/label/id/'}
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'description'}}),defineEmits:()=>()=>{},dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'Artist',album:'Album',providers:['qobuz','apple','mora'],links}:{url:links[params.provider],meta:params.provider==='mora'?{description:'Description'}:{}}}},'provider,candidateField,switchProvider,fetchMetadata')
 try{
  await mount();assert.equal(vm.provider.value,'qobuz');assert.equal(vm.candidateField.value,'');assert.deepEqual(calls.filter(c=>c.action==='metadata.fetch').map(c=>c.params.provider),['qobuz']);await vm.switchProvider('mora');assert.equal(vm.candidateField.value,'Description')
  await vm.switchProvider('qobuz');assert.equal(vm.provider.value,'qobuz');assert.equal(vm.candidateField.value,'');await vm.fetchMetadata(links.qobuz,true);assert.equal(vm.provider.value,'qobuz')
 }finally{dispose()}
})

test('association selection cancellation preserves other platforms, results and saved links',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[];let mount,dispose
 const links={apple:'saved-apple'},pendingLinks={apple:'draft-apple'},cache={apple:{url:'old-cache'}}
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:'mora',pendingLinks,editorSession:sessionWithCandidates(cache)}}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,params)=>{calls.push({action,params});if(action==='metadata.context')return {artist:'Artist',album:'Album',providers:['mora','apple','qobuz'],links:{...links}};if(action==='metadata.search')return [{url:'wrong-apple'},{url:'right-apple'}];if(action==='metadata.fetch')return {url:params.url,productRef:params.url,meta:{}};return {association:true,links:params.links}}},'fetchMetadata,switchProvider,acceptField,cancelAssociationSelection,associationChanges,metadata,url,candidates,search,candidateField,busy,savedLink')
 try{
  await mount();await vm.fetchMetadata('mora-id');await vm.switchProvider('qobuz');await vm.fetchMetadata('qobuz-id');await vm.switchProvider('apple');await vm.search();await vm.fetchMetadata('wrong-apple')
  assert.deepEqual(vm.associationChanges.value,{mora:'mora-id',qobuz:'qobuz-id',apple:'wrong-apple'})
  vm.busy.value=true;vm.cancelAssociationSelection();assert.equal(vm.metadata.value.url,'wrong-apple');vm.busy.value=false
  const before=calls.length;vm.cancelAssociationSelection();assert.equal(calls.length,before);assert.equal(vm.metadata.value,null);assert.equal(vm.url.value,'');assert.equal(vm.candidates.value.length,2);assert.equal(vm.savedLink('apple'),'draft-apple');assert.deepEqual(pendingLinks,{apple:'draft-apple'});assert.deepEqual(cache,{apple:{url:'old-cache'}});assert.deepEqual(vm.associationChanges.value,{mora:'mora-id',qobuz:'qobuz-id'});assert.equal(vm.candidateField.value,true)
  await vm.switchProvider('mora');assert.equal(vm.metadata.value.url,'mora-id');await vm.switchProvider('apple');assert.equal(vm.metadata.value,null);assert.equal(vm.url.value,'');assert.equal(calls.length,before)
  await vm.acceptField();assert.deepEqual(calls.at(-1).params.links,{mora:'mora-id',qobuz:'qobuz-id'});assert.deepEqual(events.at(-1)[1].committedLinks,{mora:'mora-id',qobuz:'qobuz-id'})
 }finally{dispose()}
 assert.match(text,/class="org-product-actions"[^]*?v-if="associationMode"[^>]*class="icon-btn"[^>]*title="取消选择"[^>]*aria-label="取消选择"[^>]*@click="cancelAssociationSelection"><X class="ic"\/>/);assert.equal((text.match(/@click="cancelAssociationSelection"/g)||[]).length,1)
})

test('cancel sole candidate disables save; explicit reselection survives tab switching',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[];let mount,dispose
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:'apple'}}),defineEmits:()=>()=>{},dispatch:async(ext,action,params)=>{calls.push({action,params});if(action==='metadata.context')return {artist:'Artist',album:'Album',providers:['mora','apple','qobuz'],links:{}};if(action==='metadata.fetch')return {url:params.url,productRef:params.url,meta:{}};return {association:true,links:params.links}}},'fetchMetadata,switchProvider,acceptField,cancelAssociationSelection,associationChanges,metadata,url,candidateField')
 try{
  await mount();await vm.fetchMetadata('wrong');vm.cancelAssociationSelection();assert.equal(vm.candidateField.value,false);const before=calls.length;await vm.acceptField();assert.equal(calls.length,before)
  await vm.switchProvider('mora');await vm.switchProvider('apple');assert.equal(vm.metadata.value,null);await vm.fetchMetadata('right');await vm.switchProvider('qobuz');await vm.switchProvider('apple');assert.equal(vm.metadata.value.url,'right');await vm.acceptField();assert.deepEqual(calls.at(-1).params.links,{apple:'right'})
 }finally{dispose()}
})


test('single-field tabs follow album and track capabilities, including manual-only providers',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue')
 const platforms=['apple','mora','qobuz','ototoy','mora_lyrics','tag']
 for(const [field,expected] of Object.entries({
   description:['apple','mora','qobuz','ototoy'],copyright:['apple','mora','qobuz'],track_copyright:['mora','qobuz'],
   genre:['apple','tag'],track_genre:['apple','tag'],isrc:['apple','qobuz','tag'],lyrics:['mora_lyrics'],composer:['tag'],release_type:[]
 })){
  let mount,dispose
  const calls=[],providerDetails=platforms.map(id=>({id,label:id,enabled:true,supportsField:expected.includes(id),localSource:id==='tag'}))
  const request=async(action,params)=>{
    calls.push({action,params})
    if(action===MetadataAction.CONTEXT)return {artist:'A',album:'B',providers:platforms,providerDetails,preferredProvider:'',links:{}}
    if(action===MetadataAction.SEARCH)return [{url:params.provider+'-product'}]
    return {url:params.url,meta:{}}
  }
  const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field},request}),defineEmits:()=>()=>{}},'provider,providers,candidates,search,fetchMetadata,switchProvider,actionStatus')
  try{
   await mount();assert.deepEqual(vm.providers.value,expected)
   for(const p of platforms.filter(id=>!expected.includes(id)))await vm.switchProvider(p)
   assert.equal(vm.provider.value,'');assert.equal(calls.length,1)
   if(!expected.length)assert.equal(vm.actionStatus.value,'暂无支持此字段的来源')
   for(const p of expected){
     await vm.switchProvider(p)
     if(p==='tag'){
       assert.equal(calls.at(-1).action,MetadataAction.FETCH);assert.equal(calls.at(-1).params.provider,'tag')
       continue
     }
     await vm.search()
     assert.equal(vm.candidates.value[0].url,p+'-product')
     await vm.fetchMetadata(vm.candidates.value[0].url)
     assert.equal(vm.provider.value,p);assert.equal(calls.at(-1).params.provider,p)
   }
  }finally{dispose()}
 }
})

test('ISRC overlay and online candidates override tag suggestions, while missing copyright preserves old value',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),calls=[]
 const rows=[{id:'a',title:'A',tag_meta:{isrc:['JPABC2512345']},saved_track_meta:{meta:{isrc:['USXYZ2412345'],copyright:['Keep']},sources:{isrc:'custom',copyright:'custom'}}},{id:'b',title:'B',tag_meta:{},saved_track_meta:{meta:{},sources:{}}}]
 const data={results:{isrc:{source:'apple',productRef:'123',trackCredits:[{id:'a',matched:true,isrc:['USZZZ2512345']},{id:'b',matched:true,isrc:['USXYZ2412345']}]},track_copyright:{source:'mora',trackCredits:[{id:'a',matched:true,copyright:[]},{id:'b',matched:true,copyright:['℗ A & B']}]}}}
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a'}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:mount=>registeredActions(['online_metadata_manager'],mount)}),api:async(...args)=>{calls.push(args);return args[1]==='GET'?rows:args[2]},dispatch:async(ext,action,params)=>{if(action===MetadataAction.SAVE){calls.push([ext,action,params]);return params}return data}},'loadTracks,trackRows,trackValues,trackSource,fetchAll,save,editTrack')
 await vm.loadTracks();const [a,b]=vm.trackRows.value
 assert.deepEqual(vm.trackValues(a,'isrc'),['USXYZ2412345']);assert.equal(vm.trackSource(a,'isrc'),'custom')
 vm.editTrack(a,'isrc',['JPZZZ2512345']);assert.deepEqual(a.meta.isrc,['JPZZZ2512345'])
 await vm.fetchAll('track');assert.deepEqual(a.meta.isrc,['USZZZ2512345']);assert.deepEqual(a.meta.copyright,['Keep']);assert.deepEqual(b.meta.isrc,['USXYZ2412345']);assert.deepEqual(b.meta.copyright,['℗ A & B'])
 await vm.save();assert.deepEqual(calls.at(-1)[2].track_changes.find(t=>t.id==='a').meta.isrc,['USZZZ2512345']);assert.equal(calls.at(-1)[2].track_changes.find(t=>t.id==='a').sources.isrc,'apple')
 assert.equal(registeredActions(['online_metadata_manager'],Mount.ALBUM_META_FIELD).length,1)
})

test('registered fourth provider, platform support and per-track status are consumed from server',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),events=[];let mount,dispose;const custom={id:'fixture',label:'Fixture Catalog',enabled:true,supportsField:true};const desc=details.map(p=>({...p,supportsField:p.id==='mora'})).concat(custom)
 const rows=[{id:'a',matched:true,isrc:['Writer'],fieldResult:{status:'available'}},{id:'b',matched:true,isrc:[],fieldResult:{status:'missing'}},{id:'c',matched:false,isrc:[],fieldResult:{status:'unavailable',message:'曲目未匹配'}}]
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'isrc'}}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,p)=>action==='metadata.context'?{artist:'A',album:'B',providers:desc.map(x=>x.id),providerDetails:desc,preferredProvider:'mora',links:{}}:{url:p.url,trackField:'isrc',trackFieldSupported:p.provider==='fixture',trackCredits:rows,fieldResult:{status:'available'},meta:{}}},'provider,providers,descriptor,fetchMetadata,switchProvider,candidateField,trackStatus,missingTrackIds,acceptField')
 await mount();assert.equal(vm.provider.value,'mora');assert.deepEqual(vm.providers.value,['mora','fixture'])
 await vm.switchProvider('apple');assert.equal(vm.provider.value,'mora');await vm.fetchMetadata('123');assert.equal(vm.candidateField.value,0)
 await vm.switchProvider('fixture');await vm.fetchMetadata('r1');assert.equal(vm.descriptor.value.label,'Fixture Catalog');assert.equal(vm.trackStatus(rows[1]),'该商品暂无此信息');assert.equal(vm.trackStatus(rows[2]),'曲目未匹配');assert.equal(vm.trackStatus({fieldResult:{status:'unsupported'}}),'该来源不支持此字段');assert.equal(vm.trackStatus({fieldResult:{status:'unavailable'}}),'获取失败');assert.deepEqual(vm.missingTrackIds.value,['b']);vm.acceptField();assert.equal(setEdits(events.at(-1)[1])[0].source,'fixture');assert.deepEqual(clearIds(events.at(-1)[1]),['b']);dispose()
})

test('parallel association requests keep per-provider results and commit only completed selections',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[],waits=new Map();let mount,dispose
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:'mora'}}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,p,signal)=>{calls.push({action,p,signal});if(action==='metadata.context')return {artist:'A',album:'B',providers:['mora','apple','qobuz'],links:{}};if(action==='metadata.associate')return {association:true,links:p.links};return new Promise(resolve=>waits.set(p.provider,resolve))}},'provider,busy,anyBusy,pending,keyword,metadata,candidates,associationChanges,fetchMetadata,search,switchProvider,acceptField')
 try{
  await mount();const mora=vm.fetchMetadata('mora-id');assert.equal(vm.busy.value,true)
  await vm.switchProvider('apple');assert.equal(vm.busy.value,false);assert.equal(vm.anyBusy.value,true)
  const apple=vm.fetchMetadata('apple-id');await vm.switchProvider('qobuz');const q=vm.search('Q query')
  assert.deepEqual(Object.keys(vm.pending.value),['mora','apple','qobuz'])
  waits.get('apple')({url:'apple-id',productRef:'apple-id'});await apple;assert.equal(vm.provider.value,'qobuz');assert.equal(vm.metadata.value,null)
  waits.get('qobuz')([{url:'q-id'}]);await q;assert.deepEqual(vm.candidates.value,[{url:'q-id'}]);assert.equal(vm.anyBusy.value,true)
  await vm.acceptField();assert.equal(calls.some(c=>c.action==='metadata.associate'),false)
  await vm.switchProvider('apple');assert.equal(vm.metadata.value.url,'apple-id');assert.equal(vm.keyword.value,'B');assert.equal(vm.busy.value,false)
  waits.get('mora')({url:'mora-id',productRef:'mora-id'});await mora;assert.equal(vm.metadata.value.url,'apple-id');assert.equal(vm.anyBusy.value,false)
  await vm.switchProvider('mora');assert.equal(vm.metadata.value.url,'mora-id');await vm.switchProvider('qobuz');assert.deepEqual(vm.candidates.value,[{url:'q-id'}]);assert.equal(vm.keyword.value,'Q query')
  await vm.acceptField();assert.deepEqual(calls.at(-1).p.links,{apple:'apple-id',mora:'mora-id'})
 }finally{dispose()}
})

test('120-second timeout releases only its provider, retry preserves original URL and ignores late result',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),timers=new Map(),calls=[];let mount,dispose,next=0,late,attempt=0
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},setTimeout:(fn,ms)=>{timers.set(++next,{fn,ms});return next},clearTimeout:id=>timers.delete(id),defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:'mora'}}),defineEmits:()=>()=>{},dispatch:async(ext,action,p,signal)=>{calls.push({action,p,signal});if(action==='metadata.context')return {artist:'A',album:'B',providers:['mora','apple'],links:{}};if(p.provider==='mora'&&++attempt===1)return new Promise(resolve=>late=resolve);return {url:p.url,productRef:p.url}}},'provider,busy,anyBusy,metadata,notice,retryNotice,retryCurrent,error,fetchMetadata,switchProvider,associationChanges')
 try{
  await mount();const first=vm.fetchMetadata('slow',true),deadline=[...timers.values()].find(t=>t.ms===120000);assert.ok(deadline)
  await vm.switchProvider('apple');await vm.fetchMetadata('apple-id');assert.equal(vm.metadata.value.url,'apple-id')
  deadline.fn();await first;assert.equal(calls.find(c=>c.p.url==='slow').signal.aborted,true);assert.equal(vm.anyBusy.value,false);assert.match(vm.notice.value,/120 秒/);assert.equal(vm.metadata.value.url,'apple-id')
  await vm.retryNotice.value();assert.equal(vm.provider.value,'mora');assert.deepEqual(calls.at(-1).p,{albumId:'a',field:'identifiers',initialProvider:'mora',provider:'mora',url:'slow',refresh:true});assert.equal(vm.metadata.value.url,'slow');assert.equal(vm.error.value,'')
  late({url:'late',productRef:'late'});await Promise.resolve();await Promise.resolve();assert.equal(vm.metadata.value.url,'slow');assert.deepEqual(vm.associationChanges.value,{apple:'apple-id',mora:'slow'})
 }finally{dispose()}
})

test('all three catalog providers share the 120-second Search and Fetch deadline',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue')
 for(const provider of ['apple','mora','qobuz']){
  for(const action of [MetadataAction.SEARCH,MetadataAction.FETCH]){
   const timers=new Map();let mount,dispose,next=0,signal,finish
   const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},setTimeout:(fn,ms)=>{timers.set(++next,{fn,ms});return next},clearTimeout:id=>timers.delete(id),defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:provider}}),defineEmits:()=>()=>{},dispatch:async(ext,a,p,s)=>{if(a===MetadataAction.CONTEXT)return {artist:'A',album:'B',providers:['apple','mora','qobuz'],links:{}};assert.equal(a,action);assert.equal(p.provider,provider);signal=s;return new Promise(resolve=>finish=resolve)}},'request,anyBusy,notice')
   try{
    await mount();const result=vm.request(action,{provider,...(action===MetadataAction.SEARCH?{keyword:'B'}:{url:'fixture'})})
    assert.deepEqual([...timers.values()].map(t=>t.ms),[120000]);assert.equal(signal.aborted,false);assert.equal(vm.anyBusy.value,true)
    if(action===MetadataAction.SEARCH){finish([]);assert.deepEqual(await result,[]);assert.equal(signal.aborted,false)}
    else{[...timers.values()][0].fn();assert.equal(await result,null);assert.equal(signal.aborted,true);assert.match(vm.notice.value,/120 秒/)}
    assert.equal(vm.anyBusy.value,false);assert.ok(![...timers.values()].some(t=>t.ms===120000))
   }finally{dispose()}
  }
 }
})

test('closing the panel aborts every concurrent lookup without late state or toast',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),signals=[];let mount,dispose
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:'mora'}}),defineEmits:()=>()=>{},dispatch:async(ext,action,p,signal)=>{if(action==='metadata.context')return {artist:'A',album:'B',providers:['mora','apple'],links:{}};signals.push(signal);return new Promise(()=>{})}},'fetchMetadata,switchProvider,notice,associationChanges')
 await mount();const one=vm.fetchMetadata('1');await vm.switchProvider('apple');const two=vm.fetchMetadata('2');dispose();await Promise.all([one,two]);assert.equal(signals.length,2);assert.ok(signals.every(s=>s.aborted));assert.equal(vm.notice.value,'');assert.deepEqual(vm.associationChanges.value,{})
})

test('shared field order and labels; a singleton source is replaceable and fallbacks use registry options only',async()=>{
 const text=await read('extensions/online_metadata_manager/MetadataSettings.vue'),editor=await read('features/metadata/components/AlbumMetaDialog.vue');let mount,dispose
 assert.deepEqual(fields.map(x=>x.key),['description','release_date','copyright','record_label','genre','release_type']);assert.equal(trackFields,metadataFields.track);assert.deepEqual(metadataFields.track.map(x=>x.key),['release_date','isrc','copyright','composer','lyricist','arranger','producer','credits','genre']);assert.equal(fields.find(x=>x.key==='genre').label,'流派');assert.match(editor,/:placeholder="'输入'\+f.label"/)
 const profile={album:{description:['apple']},track:{lyricist:['mora']}}
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,defineEmits:()=>()=>{},dispatch:async()=>({profile,fieldProviders:{album:{description:['apple','qobuz','mora']},track:{lyricist:['mora']}}})},'profile,chipOptions,chipAction,options,add')
 await mount();const values=vm.profile.value.album.description
 const opts=vm.chipOptions(values,0,'apple','album','description');assert.deepEqual(opts.filter(x=>!x.disabled).map(x=>x.value),['apple','replace:qobuz','replace:mora','action:remove']);assert.ok(!opts.find(x=>x.value==='action:remove').disabled)
 vm.chipAction(values,0,'replace:qobuz','album','description');assert.deepEqual(values,['qobuz']);vm.add(values,'apple');vm.chipAction(values,1,'action:up','album','description');assert.deepEqual(values,['apple','qobuz']);vm.chipAction(values,0,'action:remove','album','description');assert.deepEqual(values,['qobuz']);vm.chipAction(values,0,'replace:unknown','album','description');assert.deepEqual(values,['qobuz']);vm.chipAction(values,0,'action:remove','album','description');assert.deepEqual(values,[]);vm.add(values,'apple');assert.deepEqual(values,['apple'])
 assert.deepEqual(vm.options('track','lyricist'),[]);assert.deepEqual(vm.chipOptions(['mora'],0,'mora','track','lyricist').filter(x=>!x.disabled).map(x=>x.value),['mora','action:remove']);dispose()
})

test('association preflight uses current configured candidates and live provider labels, including newly registered providers',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue');let mount,dispose
 const custom={id:'fixture',label:'External Demo',enabled:true}
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:'fixture',preflightMissing:['fixture','apple','disabled','fixture']}}),defineEmits:()=>()=>{},dispatch:async()=>({artist:'A',album:'B',providers:['fixture','apple','mora'],providerDetails:[custom,{id:'apple',label:'Renamed Apple',enabled:true},{id:'mora',label:'mora',enabled:true},{id:'disabled',label:'Disabled',enabled:false}],links:{}})},'provider,notice,providers')
 await mount();assert.equal(vm.provider.value,'fixture');assert.deepEqual(vm.providers.value,['fixture','apple','mora']);assert.match(vm.notice.value,/当前来源规范/);assert.match(vm.notice.value,/External Demo、Renamed Apple/);assert.doesNotMatch(vm.notice.value,/Disabled|mora/);dispose()
})


test('association search shortcuts and one-click search share the current keyword across enabled providers only',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[],waiting=new Map();let mount,dispose
 const ids=['apple','mora','qobuz','fixture']
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:'apple'}}),defineEmits:()=> (...a)=>events.push(a),dispatch:async(ext,action,p)=>{
   calls.push({action,p});if(action==='metadata.context')return {artist:' Album Artist ',album:' Album ',providers:ids,links:{qobuz:'saved'}}
   if(action==='metadata.search')return new Promise((resolve,reject)=>waiting.set(p.provider,{resolve,reject}))
   if(action==='metadata.fetch')return {url:p.url,productRef:p.url}
   throw Error('unexpected action '+action)
 }},'keyword,searchOptions,searchAll,search,switchProvider,provider,candidates,metadata,anyBusy,busy,associationChanges,error,retryCurrent,acceptField,fetchMetadata')
 await mount();assert.equal(vm.keyword.value,'Album');assert.deepEqual(vm.searchOptions.value.map(o=>o.term),['Album','Album Artist','Album Artist Album'])
 vm.keyword.value=vm.searchOptions.value[1].term;assert.equal(vm.keyword.value,'Album Artist');vm.keyword.value=vm.searchOptions.value[2].term;assert.equal(vm.keyword.value,'Album Artist Album')
 vm.keyword.value='manual'
 // Existing chosen product remains intact while searching.
 await vm.fetchMetadata('chosen');const batch=vm.searchAll();assert.equal(waiting.size,4);assert.equal(vm.anyBusy.value,true)
 assert.deepEqual(calls.filter(c=>c.action==='metadata.search').map(c=>[c.p.provider,c.p.keyword]),ids.map(p=>[p,'manual']))
 await vm.searchAll();assert.equal(calls.filter(c=>c.action==='metadata.search').length,4)
 await vm.switchProvider('qobuz');assert.equal(vm.keyword.value,'manual');assert.equal(vm.busy.value,true)
 waiting.get('apple').resolve([{url:'apple-result'}]);waiting.get('fixture').resolve([{url:'fixture-result'}]);waiting.get('mora').reject(Error('offline'));waiting.get('qobuz').resolve([{url:'qobuz-result'}]);await batch
 assert.equal(vm.anyBusy.value,false);assert.deepEqual(vm.candidates.value,[{url:'qobuz-result'}]);assert.equal(vm.metadata.value.url,'saved')
 assert.equal(calls.filter(c=>c.action==='metadata.fetch').length,2);assert.deepEqual(vm.associationChanges.value,{apple:'chosen'})
 await vm.switchProvider('apple');assert.equal(vm.metadata.value.url,'chosen');assert.deepEqual(vm.candidates.value,[{url:'apple-result'}])
 await vm.switchProvider('mora');assert.equal(vm.error.value,'offline');assert.equal(typeof vm.retryCurrent.value,'function')
 const retry=vm.retryCurrent.value();waiting.get('mora').resolve([{url:'mora-result'}]);await retry;assert.deepEqual(vm.candidates.value,[{url:'mora-result'}]);assert.equal(vm.error.value,'')
 await vm.switchProvider('fixture');assert.deepEqual(vm.candidates.value,[{url:'fixture-result'}]);assert.equal(vm.keyword.value,'manual')
 vm.keyword.value=' ';await vm.searchAll();assert.equal(calls.filter(c=>c.action==='metadata.search').length,5)
 assert.equal(calls.some(c=>c.action==='metadata.associate'),false);assert.equal(events.some(e=>e[0]==='result'),false);dispose()
})

test('association batch aborts all searches on close and preserves original single-field default',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue');let mount,dispose;const signals=[]
 function panel(field){return make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field}}),defineEmits:()=>()=>{},dispatch:async(ext,action,p,signal)=>{if(action==='metadata.context')return {artist:'A',album:'B',providers:['apple','mora'],links:{}};signals.push(signal);return new Promise(()=>{})}},'keyword,searchAll,candidates,associationChanges')}
 let vm=panel('description');await mount();assert.equal(vm.keyword.value,'A B');await vm.searchAll();assert.equal(signals.length,0);dispose()
 vm=panel('identifiers');await mount();assert.equal(vm.keyword.value,'B');const batch=vm.searchAll();assert.equal(signals.length,2);dispose();await batch;assert.ok(signals.every(s=>s.aborted));assert.deepEqual(vm.candidates.value,[]);assert.deepEqual(vm.associationChanges.value,{})
})


test('association keyword shortcuts are lightweight fill buttons and all-platform search is a header icon',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),wrapper=await read('extensions/online_metadata_manager/AssociationPanel.vue'),dialog=await read('shared/ui/UiDialog.vue')
 const caption=text.match(/<div v-if="associationMode&&local" class="org-search-caption">([\s\S]*?)<\/div>/)?.[1]
 assert.ok(caption);assert.match(caption,/<label for="association-search-keyword">搜索关键词<\/label>/)
 assert.match(caption,/<span class="org-search-shortcuts">[\s\S]*class="org-search-shortcut"[\s\S]*:disabled="busy\|\|!option.term" @click="keyword=option.term"/)
 assert.doesNotMatch(caption,/aria-pressed|aria-selected|role="tab|class="btn|searchAll/)
 const style=text.match(/\.org-search-shortcut\{([^}]+)\}/)?.[1]
 assert.ok(style);assert.match(style,/background:var\(--surface2\)/);assert.match(style,/border:1px solid var\(--line\)/);assert.match(style,/border-radius:6px/);assert.match(style,/padding:3px 8px/)
 assert.match(text,/\.org-search-caption\{[^}]*flex-wrap:wrap/);assert.match(text,/\.org-search-shortcuts\{[^}]*flex-wrap:wrap/)
 assert.match(text,/\.org-search-shortcut:focus-visible\{[^}]*outline:/);assert.match(text,/\.org-search-shortcut:disabled\{[^}]*opacity:/)
 const header=text.match(/<div v-if="local" class="org-status">([^\n]*?)<\/div>/)?.[1]
 assert.ok(header);assert.doesNotMatch(header,/searchAll|一键搜索/)
 assert.match(text,/<Teleport v-if="associationMode&&headerActions" :to="headerActions"><button type="button" class="icon-btn" title="一键搜索" aria-label="一键搜索" :disabled="anyBusy\|\|!local\?\.providers\?\.length\|\|!keyword.trim\(\)" @click="searchAll"><Search class="ic" aria-hidden="true"\/><\/button><\/Teleport>/)
 assert.match(wrapper,/<template #header-actions><span ref="headerActions" class="association-header-actions"\/><\/template>/)
 assert.match(wrapper,/<MetadataPanel[^>]*:header-actions="headerActions"[^>]*@result="emit\('result',\$event\)" @close="emit\('close'\)"/)
 assert.match(wrapper,/\.association-header-actions\{display:flex;align-items:center;flex:none\}/)
 assert.match(dialog,/<slot name="header-actions"\/><button type="button" class="icon-btn" aria-label="关闭"/)
 assert.match(dialog,/\.ui-dialog-head-with-actions\{align-items:center;gap:4px\}/)
 const action=registeredActions(['online_metadata_manager'],Mount.ALBUM_META_IDENTIFIERS)[0];assert.equal(action.ownsDialog,true)
 const searchRow=text.match(/<div class="org-search"><input :id="associationMode\?'association-search-keyword':undefined"([^\n]*?)<\/div>/)?.[1]
 assert.ok(searchRow);assert.match(searchRow,/@click="search"><Search class="ic"\/>搜索<\/button>$/)
 assert.doesNotMatch(searchRow,/searchAll|一键搜索/)
 assert.equal((text.match(/@click="searchAll"/g)||[]).length,1)
 assert.doesNotMatch(text,/org-association-search-all|org-search-links|org-search-link\b/)
 assert.match(text,/<label v-if="!storedOnly&&!descriptor\.localSource">\{\{descriptor.inputLabel\|\|'专辑链接或 ID'\}\}/)
 assert.match(text,/class="org-inline org-provider-tabs"/)
})


test('tag source picker uses declared nonempty local values without the online extension or source policy',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue')
 const tags={isrc:['JPABC2512345'],composer:['Tag composer'],genre:['Rock']}
 const rows=[{id:'a',title:'With tags',tag_meta:{...tags,copyright:['Undeclared']}},{id:'b',title:'Without tags',tag_meta:{}}]
 const vm=make(text,{ref,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a'}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:()=>[]}),api:async()=>rows},
  'loadTracks,trackRows,fieldSourceOptions,selectTrackSource,selectAlbumSource,draft')
 await vm.loadTracks()
 for(const [field,value] of Object.entries(tags)){
  assert.ok(trackFields.find(f=>f.key===field).tagFields.length)
  assert.deepEqual(vm.fieldSourceOptions('','track',field,'a').map(o=>o.value),['tag','custom'])
  assert.deepEqual(vm.fieldSourceOptions('','track',field,'b').map(o=>o.value),['custom'])
  vm.selectTrackSource(vm.trackRows.value[0],field,'tag')
  assert.deepEqual(vm.trackRows.value[0].meta[field],value)
 }
 assert.deepEqual(vm.fieldSourceOptions('','track','copyright','a').map(o=>o.value),['custom'])
 assert.deepEqual(vm.fieldSourceOptions('','album','genre').map(o=>o.value),['tag','custom'])
 vm.selectAlbumSource('genre','tag')
 assert.deepEqual(vm.draft.value.genre,['Rock'])
 const albumGenre=fields.find(f=>f.key==='genre'),original=albumGenre.tagFields
 try{
  delete albumGenre.tagFields
  assert.deepEqual(vm.fieldSourceOptions('','album','genre').map(o=>o.value),['custom'])
  assert.deepEqual(vm.fieldSourceOptions('','track','genre','a').map(o=>o.value),['tag','custom'])
 }finally{albumGenre.tagFields=original}
})

test('mora Lyrics stays a provider while the source picker, saved draft and all adoption paths use mora',async()=>{
 const cfg=JSON.parse(await readFile(new URL('../../../backend/extensions/catalog/providers/mora_lyrics.json',import.meta.url),'utf8'))
 const lyrics={id:cfg.id,label:cfg.label,source:cfg.source,...cfg.presentation,enabled:true,supportsField:true}
 const providerDetails=[...details,lyrics],url='https://mora.jp/package/123/CAT/',value=['Line one\nLine two']
 const track={id:'a',title:'Song',matched:true,lyrics:value,fieldResult:{status:FieldStatus.AVAILABLE}}
 const dialog=await read('features/metadata/components/AlbumMetaDialog.vue'),saved=[]
 const extensions={actions:key=>registeredActions(['online_metadata_manager'],key)}
 const dispatch=async(_,action)=>action===SettingsAction.GET?{providerDetails}:
   {scope:'track',field:'lyrics',candidates:{mora_lyrics:{a:value}},failures:{}}
 const open=()=>make(dialog,{ref,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'album'}}),defineEmits:()=>()=>{},useExtensions:()=>extensions,dispatch,
   api:async(_,method,data)=>{if(method==='GET')return [{id:'a',title:'Song',saved_track_meta:saved.at(-1)?.track_changes[0]}];saved.push(data);return data}},
   'loadTracks,trackRows,loadFieldCandidates,fieldSourceOptions,sourceSelectionId,selectTrackSource,save')
 const editor=open()
 await editor.loadTracks();await editor.loadFieldCandidates('track','lyrics')
 const options=(vm,source)=>vm.fieldSourceOptions(source,'track','lyrics','a')
 assert.deepEqual(options(editor,''),[{value:'mora',label:'mora'},{value:'custom',label:'自定义'}])
 editor.selectTrackSource(editor.trackRows.value[0],'lyrics','mora')
 assert.deepEqual(editor.trackRows.value[0].meta.lyrics,value)
 await editor.save()
 assert.deepEqual(saved[0].track_changes[0].sources,{lyrics:'mora'})
 const reopened=open()
 await reopened.loadTracks()
 const source=reopened.trackRows.value[0].sources.lyrics
 assert.equal(options(reopened,source)[0].label,'mora')
 await reopened.loadFieldCandidates('track','lyrics')
 assert.deepEqual(options(reopened,source),options(editor,''))
 assert.equal(reopened.sourceSelectionId(source,'track','lyrics','a'),'mora')
 let init,dispose,result
 const panel=make(await read('extensions/shared/catalog/MetadataPanel.vue'),{ref,onMounted:f=>init=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},
   defineProps:()=>({context:{albumId:'album',field:'lyrics'}}),defineEmits:()=>(event,data)=>{if(event==='result')result=data},
   dispatch:async(_,action)=>action===MetadataAction.CONTEXT?{album:'Album',artist:'Artist',providers:[cfg.id],providerDetails,links:{[cfg.id]:url}}:{url,trackCredits:[track]}},
   'provider,providerLabels,switchProvider,acceptField')
 try{
   await init()
   await panel.switchProvider(cfg.id)
   assert.equal(panel.provider.value,'mora_lyrics')
   assert.equal(panel.providerLabels.value.mora_lyrics,'mora Lyrics')
   await panel.acceptField()
   assert.equal(result.edits[0].source,'mora')
   assert.deepEqual(result.links,{mora_lyrics:url})
 }finally{dispose()}
 const batch=editorResult.batchEditorResult('track',{providerSources:{[cfg.id]:cfg.source},results:{lyrics:{source:cfg.id,productRef:url,trackCredits:[track]}}})
 assert.deepEqual(batch.edits,result.edits)
 assert.deepEqual(batch.links,{mora_lyrics:url})
})

test('source picker keeps linked album values separate from ten tracks and uses the same genre defaults as batch',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),requests=[],saved=[]
 const tracks=Array.from({length:10},(_,i)=>({id:String(i),title:'Track '+i}))
 const genres=['Music','Rock','Jazz'],album={copyright:{apple:'Apple album',mora:'mora album'},release_date:{apple:'2020-01-02'},genre:{apple:genres,qobuz:['Music']}}
 const track={genre:{apple:Object.fromEntries(tracks.map(({id})=>[id,id==='9'?['Music']:['Pop','Music','Jazz']]))}}
 const extensions={actions:key=>registeredActions(['online_metadata_manager'],key)}
 const dispatch=async(_,action,params)=>{
   if(action===SettingsAction.GET)return {providerDetails:details}
   requests.push(params)
   const {scope,field}=params
   return {scope,field,candidates:({album,track})[scope][field],failures:{}}
 }
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album_meta:{meta:{copyright:'Old'},sources:{copyright:'Apple Music'}}}}),defineEmits:()=>()=>{},useExtensions:()=>extensions,dispatch,
   api:async(_,method,data)=>{if(method==='GET')return tracks;saved.push(data);return data}},
   'loadTracks,trackRows,loadFieldCandidates,fieldSourceOptions,sourceSelectionId,selectAlbumSource,selectTrackSource,sources,draft,save')
 await vm.loadTracks()
 for(const field of ['copyright','release_date','genre'])await vm.loadFieldCandidates('album',field)
 await vm.loadFieldCandidates('track','genre')
 assert.deepEqual(requests.map(p=>[p.scope,p.field]),[['album','copyright'],['album','release_date'],['album','genre'],['track','genre']])
 assert.equal(vm.sourceSelectionId(vm.sources.value.copyright,'album','copyright'),'apple')
 for(const source of ['mora','apple','mora','apple']){
   vm.selectAlbumSource('copyright',source)
   assert.equal(vm.draft.value.copyright,album.copyright[source])
   assert.deepEqual(vm.fieldSourceOptions(vm.sources.value.copyright,'album','copyright').map(o=>o.value),['apple','mora','custom'])
 }
 vm.selectAlbumSource('release_date','apple')
 vm.selectAlbumSource('genre','apple')
 assert.deepEqual(vm.fieldSourceOptions('','album','genre').map(o=>o.value),['apple','custom'])
 assert.deepEqual(vm.draft.value.genre,['Rock'])
 assert.deepEqual(vm.draft.value.genre,editorResult.batchEditorResult('album',{results:{genre:{source:'apple',meta:{genre:genres}}}}).edits[0].value)
 assert.deepEqual(genres,['Music','Rock','Jazz'])
 vm.selectTrackSource(vm.trackRows.value[0],'genre','apple')
 assert.deepEqual(vm.trackRows.value[0].meta.genre,['Pop'])
 assert.deepEqual(vm.fieldSourceOptions('','track','genre','9').map(o=>o.value),['custom'])
 await vm.save()
 assert.deepEqual(saved[0].meta,{copyright:'Apple album',release_date:'2020-01-02',genre:['Rock']})
 assert.deepEqual(saved[0].track_changes.map(t=>t.meta),[{genre:['Pop']}])
})

test('source picker rejects mismatched responses and stale candidates after an association change',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue')
 let resolveOld,commit,reply
 const extensions={actions:key=>registeredActions(['online_metadata_manager'],key),open:(_,context,accept)=>commit=accept}
 const dispatch=async(_,action)=>action===SettingsAction.GET?{providerDetails:details}:reply
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a'}}),defineEmits:()=>()=>{},useExtensions:()=>extensions,dispatch},
   'editAssociation,loadFieldCandidates,sourceCandidateErrors,fieldSourceOptions,selectAlbumSource,draft')
 const load=()=>vm.loadFieldCandidates('album','copyright')
 reply={scope:'track',field:'copyright',candidates:{apple:{t:['wrong']}}}
 await load()
 assert.ok(vm.sourceCandidateErrors.value['album.copyright'].length)
 reply=new Promise(resolve=>resolveOld=resolve)
 const old=load()
 await new Promise(resolve=>setImmediate(resolve))
 vm.editAssociation({});commit({committedLinks:{apple:'123'}})
 reply={scope:'album',field:'copyright',candidates:{apple:'New',mora:{t:['wrong']}}}
 await load()
 resolveOld({...reply,candidates:{apple:'Old'}});await old
 assert.deepEqual(vm.fieldSourceOptions('','album','copyright').map(o=>o.value),['apple','custom'])
 vm.selectAlbumSource('copyright','apple')
 assert.equal(vm.draft.value.copyright,'New')
})

test('linked nonempty values determine provenance options while source policy controls automatic use',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),opened=[],calls=[];let mount
 const manual={id:'ototoy',label:'OTOTOY',enabled:true,supported:1,supportsField:true}
 const extensions={actions:key=>registeredActions(['online_metadata_manager'],key),open:(...args)=>opened.push(args),active:ref(null),close(){}}
 const dispatch=async(_,action,{scope,field})=>action===MetadataAction.FIELD_CANDIDATES
   ?{scope,field,candidates:field==='description'?{ototoy:'Anime ED'}:{apple:'Rights'},failures:{}}
   :{providerDetails:[...details,manual],fieldProviders:{album:{description:['apple','mora','qobuz','ototoy'],copyright:['apple','mora','qobuz']},track:{composer:['apple','mora','qobuz']}}}
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album:'Album',album_meta:{meta:{copyright:'Rights'},sources:{copyright:'apple'}}}}),defineEmits:()=>()=>{},useExtensions:()=>extensions,dispatch,api:async(...args)=>{calls.push(args);return args[2]}},'draft,sources,actions,fetchField,fieldSourceOptions,loadFieldCandidates,sourceOptions,save')
 await mount();assert.equal(vm.sourceOptions.value.some(x=>x.value==='ototoy'),true)
 assert.deepEqual(vm.fieldSourceOptions('','album','description').map(o=>o.value),['custom'])
 await vm.loadFieldCandidates('album','description');await vm.loadFieldCandidates('album','copyright')
 assert.equal(vm.fieldSourceOptions('','album','description').some(x=>x.value==='ototoy'),true)
 assert.equal(vm.fieldSourceOptions('','album','copyright').some(x=>x.value==='ototoy'),false)
 vm.fetchField('description',vm.actions.value.description[0]);acceptFixture(opened[0],{source:'ototoy',productRef:'1266083',meta:{description:'Anime ED'}})
 assert.equal(vm.draft.value.description,'Anime ED');assert.equal(vm.sources.value.description,'ototoy')
 assert.equal(vm.fieldSourceOptions(vm.sources.value.description,'album','description')[0].label,'OTOTOY')
 assert.equal(vm.fieldSourceOptions(vm.sources.value.copyright,'album','copyright').some(x=>x.value==='ototoy'),false)
 assert.equal(calls.length,0);await vm.save();assert.deepEqual(calls.at(-1)[2].params.links,{ototoy:'1266083'})
 assert.equal(calls.at(-1)[2].params.sources.description,'ototoy')
 const panel=await read('extensions/shared/catalog/MetadataPanel.vue'),requests=[];let init,dispose
 const ui=make(panel,{ref,computed,onMounted:f=>init=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'description'}}),defineEmits:()=>()=>{},dispatch:async(ext,action,p)=>{requests.push({action,p});if(action==='metadata.context')return {artist:'Artist',album:'Album',providers:[...details.map(d=>d.id),'ototoy'],providerDetails:[...details,manual],preferredProvider:'qobuz',links:{ototoy:'1266083'}};return {url:'1266083',meta:{description:'Anime ED'},albumFieldResults:{description:{status:'available'}},raw:'{}',format:'json'}}},'provider,providers,switchProvider,candidateField')
 await init();assert.equal(ui.provider.value,'qobuz');assert.equal(requests.length,1)
 await ui.switchProvider('ototoy');assert.equal(ui.provider.value,'ototoy');assert.equal(requests.at(-1).p.provider,'ototoy');assert.equal(ui.candidateField.value,'Anime ED');dispose()
})

test('shared product acceptance confirms actual ISRC conflicts and cancellation has no side effects',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue')
 const conflict={id:'t',title:'Song',disc:1,track:1,tagIsrc:'JPABC2512345',remoteIsrc:'USABC2512345'}
 assert.match(text,/metadata\.productTracks/);assert.match(text,/ISRC：\{\{t\.isrc/);assert.doesNotMatch(text,/window\.confirm/);assert.match(text,/<IsrcConfirmDialog/)
 for(const field of ['identifiers','description','isrc',undefined]){
  const calls=[],events=[];let mount,dispose,conflicts=[conflict]
  const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:field?{albumId:'a',field,initialProvider:'apple'}:{scanId:'s',groupId:'g'},selectYear:!field}),defineEmits:()=> (...a)=>events.push(a),dispatch:async(ext,action,p)=>{
   calls.push({action,p});if(action==='metadata.context')return {artist:'A',album:'B',providers:['apple','qobuz','mora'],links:{},preferredProvider:'apple'}
   if(action==='metadata.associate')return {association:true,links:p.links}
   return {url:p.url,productRef:p.url,date:'2024-01-01',meta:{description:'D'},trackCredits:[{id:'t',matched:true,isrc:['USABC2512345']}],isrcConflicts:p.provider==='mora'?[]:conflicts}
  }},'fetchMetadata,switchProvider,acceptField,acceptYear,confirmIsrc,isrcConflicts,finishIsrcConfirmation')
  try{
   await mount();await vm.switchProvider('apple');await vm.fetchMetadata('a1')
   if(field==='identifiers'){await vm.switchProvider('qobuz');await vm.fetchMetadata('q1');await vm.switchProvider('mora')}
   const accept=field?vm.acceptField:vm.acceptYear
   const pending=accept();assert.equal(vm.isrcConflicts.value[0].tagIsrc,'JPABC2512345');assert.equal(vm.isrcConflicts.value[0].remoteIsrc,'USABC2512345')
   if(field==='identifiers')assert.deepEqual(vm.isrcConflicts.value.map(t=>t.providerLabel),['Apple Music','Qobuz'])
   assert.equal(events.filter(e=>['result','year'].includes(e[0])).length,0);assert.equal(calls.filter(c=>c.action==='metadata.associate').length,0)
   vm.finishIsrcConfirmation(false);await pending;assert.equal(events.filter(e=>['result','year'].includes(e[0])).length,0)
   const accepted=accept();vm.finishIsrcConfirmation(true);await accepted;assert.equal(events.filter(e=>['result','year'].includes(e[0])).length,1)
   assert.equal(vm.confirmIsrc([],()=>true),true);assert.deepEqual(vm.isrcConflicts.value,[])
  }finally{dispose()}
 }
})


test('one-click acquisition waits for extension-owned confirmation in both scopes',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),dialog=await read('extensions/shared/catalog/IsrcConfirmDialog.vue')
 assert.match(dialog,/<UiDialog/);assert.doesNotMatch(text,/extensions\/shared|extensions\/dispatch|IsrcConfirm|isrcConflicts|defaultGenres/)
 const conflict={provider:'apple',id:'t',title:'Song',disc:1,track:1,tagIsrc:'JPABC2512345',remoteIsrc:'USABC2512345'}
 for(const scope of ['album','track']){
  const calls=[],requests=[];let dispose,conflicts=[conflict],decide
  const result=scope==='album'?{description:{source:'apple',productRef:'123',meta:{description:'New'}}}:{isrc:{source:'apple',productRef:'123',trackCredits:[{id:'t',matched:true,isrc:['USABC2512345']}]}}
  const vm=make(text,{ref,onBeforeUnmount:f=>dispose=f,defineProps:()=>({album:{album_id:'a',album_meta:{meta:{description:'Old'}}}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:mount=>registeredActions(['online_metadata_manager'],mount),request:(mount,context)=>{requests.push({mount,context});return new Promise(r=>decide=r)}}),api:async(...a)=>{calls.push(a);return [{id:'t',title:'Song',tag_meta:{isrc:['JPABC2512345']},saved_track_meta:{meta:{},sources:{}}}]},dispatch:async()=>({results:result,isrcConflicts:conflicts})},'fetchAll,draft,trackRows,fetchingAll,editorSession')
  const pending=vm.fetchAll(scope);await new Promise(setImmediate);assert.equal(requests[0].mount,'metadata-manager.batch.confirm');assert.equal(requests[0].context.conflicts.length,1);assert.equal(vm.fetchingAll.value,true);assert.equal(vm.draft.value.description,'Old');assert.equal(calls.length,0);assert.deepEqual(catalogSession(vm.editorSession).links,{})
  decide(false);await pending;assert.equal(vm.fetchingAll.value,false);assert.equal(vm.draft.value.description,'Old');assert.equal(calls.length,0);assert.deepEqual(catalogSession(vm.editorSession).links,{})
  const accepted=vm.fetchAll(scope);await new Promise(setImmediate);decide(true);await accepted
  if(scope==='album')assert.equal(vm.draft.value.description,'New');else assert.deepEqual(vm.trackRows.value[0].meta.isrc,['USABC2512345'])
  assert.equal(catalogSession(vm.editorSession).links.apple,'123');assert.equal(vm.fetchingAll.value,false)
  conflicts=[];await vm.fetchAll(scope);assert.equal(requests.length,2);dispose()
 }
})

test('one-click clear follows current scope, preserves other draft and associations, and saves only explicitly',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue')
 const row={id:'t',title:'Song',tag_meta:{isrc:['JPABC2512345']},saved_track_meta:{meta:{isrc:['USABC2512345']},sources:{isrc:'apple'}}}
 for(const scope of ['album','tracks'])for(const loaded of [false,true]){
  const calls=[],events=[]
  const vm=make(text,{ref,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album_meta:{meta:{description:'Intro'},sources:{description:'apple'}}}}),defineEmits:()=> (...a)=>events.push(a),useExtensions:()=>({actions:()=>[]}),api:async(...a)=>{calls.push(a);return a[1]==='GET'?[row]:a[2]}},'draft,sources,trackRows,loadTracks,trackValues,trackChanges,clearAll,save,editTrack,editorSession,switchTab,applyEdits')
  if(loaded){await vm.loadTracks();vm.editTrack(vm.trackRows.value[0],'genre',['Unsaved'])}
  if(scope==='tracks'){vm.switchTab('tracks');await new Promise(setImmediate)}
  vm.applyEdits(stageFixture(vm.editorSession,singleEditorResult('description','apple','123','Intro')),'album');const before=calls.length;vm.clearAll();assert.equal(calls.length,before);assert.deepEqual(catalogSession(vm.editorSession).links,{apple:'123'})
  if(!loaded&&scope==='album')await vm.loadTracks()
  if(scope==='album'){
   assert.deepEqual(vm.draft.value,{});assert.deepEqual(vm.sources.value,{});assert.deepEqual(vm.trackRows.value[0].meta.isrc,['USABC2512345']);if(loaded)assert.deepEqual(vm.trackRows.value[0].meta.genre,['Unsaved'])
  }else{
   assert.deepEqual(vm.draft.value,{description:'Intro'});assert.deepEqual(vm.sources.value,{description:'apple'});assert.deepEqual(vm.trackRows.value[0].meta,{});assert.deepEqual(vm.trackValues(vm.trackRows.value[0],'isrc'),[]);vm.editTrack(vm.trackRows.value[0],'isrc',['JPABC2512345'])
  }
  await vm.save();const payload=calls.at(-1)[2].params;assert.equal(Boolean(payload.clear_tracks),scope==='tracks');assert.deepEqual(payload.meta,{});assert.deepEqual(payload.links,{apple:'123'});assert.equal(Boolean(payload.track_changes),loaded||scope==='tracks');assert.equal(events.at(-1)[2],loaded||scope==='tracks')
 }
 assert.match(text,/@click="clearAll"[^>]*><Trash2 class="ic"\/>清空本页/)
})


test('late track loads never adopt raw values even when ISRC stays selected',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue')
 for(const leave of [false,true]){
  const calls=[];let resolve
  const pending=new Promise(r=>resolve=r)
  const row={id:'t',title:'Song',tag_meta:{composer:['Local'],isrc:['JPABC2512345']},saved_track_meta:{meta:{},sources:{}}}
  const vm=make(text,{ref,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a'}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:()=>[]}),api:async(...a)=>{calls.push(a);return a[1]==='GET'?pending:a[2]}},'switchTab,switchTrackField,save')
  vm.switchTab('tracks');vm.switchTrackField('composer');vm.switchTrackField('isrc')
  if(leave)vm.switchTab('album')
  resolve([row]);await new Promise(setImmediate)
  vm.switchTab('album');await vm.save()
  assert.deepEqual(calls.at(-1)[2].track_changes,undefined)
 }
})

test('stored Tag provenance is shown and explicit removal, clear and manual edits remain authoritative',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue')
 for(const key of ['isrc'])for(const op of ['remove','clear','empty','edit','keep']){
  const calls=[],local=key==='isrc'?['JPABC2512345']:['Local'],online=key==='isrc'?['USABC2512345']:['Online']
  const row={id:'t',title:'Song',tag_meta:{[key]:local},saved_track_meta:{meta:{[key]:online},sources:{[key]:'tag'}}}
  const vm=make(text,{ref,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a'}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:()=>[]}),api:async(...a)=>{calls.push(a);return a[1]==='GET'?[row]:a[2]}},'loadTracks,switchTab,switchTrackField,trackRows,fieldSourceOptions,trackSource,editTrack,resetTrack,clearAll,save')
  await vm.loadTracks();vm.switchTab('tracks');vm.switchTrackField(key);const t=vm.trackRows.value[0]
  assert.equal(vm.fieldSourceOptions(t.sources[key],'track',key)[0].value,'tag')
  assert.equal(vm.trackSource(t,key),'tag')
  if(op==='remove')vm.resetTrack(t,key)
  if(op==='clear')vm.clearAll()
  if(op==='empty')vm.editTrack(t,key,[])
  if(op==='edit')vm.editTrack(t,key,online)
  vm.switchTrackField('genre');vm.switchTab('album')
  assert.equal(calls.length,1);await vm.save();const p=calls.at(-1)[2]
  const expected=op==='remove'?{meta:{},sources:{}}:op==='empty'?{meta:{[key]:[]},sources:{[key]:'custom'}}:op==='edit'?{meta:{[key]:online},sources:{[key]:'custom'}}:null
  assert.deepEqual(p.track_changes,expected?[{id:'t',...expected,remove:op==='remove'?[key]:[]}]:undefined);assert.equal(Boolean(p.clear_tracks),op==='clear')
 }
})

test('one-click and single-field acquisition can overwrite adopted tag drafts and saved tag values',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue')
 for(const key of ['isrc'])for(const mode of ['single','all'])for(const saved of [true,false]){
  const local=key==='isrc'?['JPABC2512345']:['Local'],remote=key==='isrc'?['USABC2512345']:['Remote'],source=key==='isrc'?'apple':'mora',calls=[],opened=[]
  const result={source,trackCredits:[{id:'t',matched:true,[key]:remote}]}
  const row={id:'t',title:'Song',tag_meta:{[key]:local},saved_track_meta:saved?{meta:{[key]:local},sources:{[key]:'tag'}}:{meta:{},sources:{}}}
  const vm=make(text,{ref,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a'}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:mount=>registeredActions(['online_metadata_manager'],mount),open:(...a)=>opened.push(a)}),api:async(...a)=>{calls.push(a);return a[1]==='GET'?[row]:a[2]},dispatch:async()=>({results:{[key]:result}})},'loadTracks,switchTab,switchTrackField,trackRows,trackActions,fetchTrackField,fetchAll,save')
  await vm.loadTracks();vm.switchTab('tracks');vm.switchTrackField(key)
  if(mode==='single'){vm.fetchTrackField(vm.trackActions.value[0]);acceptFixture(opened[0],result)}else await vm.fetchAll()
  assert.deepEqual(vm.trackRows.value[0].meta[key],remote);assert.equal(vm.trackRows.value[0].sources[key],source)
  vm.switchTab('album');await vm.save();assert.deepEqual(calls.at(-1)[2].track_changes,[{id:'t',meta:{[key]:remote},sources:{[key]:source},remove:[]}])
 }
})


test('catalog session isolation and generic editor operations reject wrong scope without adopting links',async()=>{
 const first={},second={};catalogSession(first).candidates.apple={url:'123'};assert.deepEqual(catalogSession(second).candidates,{})
 const result=singleEditorResult('isrc','mora','m1',null,[{id:'a',isrc:['Writer']}],['b'])
 assert.deepEqual(result,{edits:[{operation:EditOperation.SET,scope:'track',field:'isrc',value:['Writer'],source:'mora',trackId:'a'},{operation:EditOperation.CLEAR,scope:'track',field:'isrc',trackId:'b'}],links:{mora:'m1'}})
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),opened=[]
 const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a'}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:()=>[],open:(...args)=>opened.push(args)}),api:async()=>[]},'fetchField,draft,editorSession')
 vm.fetchField('description',{});opened[0][2](stageFixture(vm.editorSession,result));assert.deepEqual(vm.draft.value,{});assert.deepEqual(catalogSession(vm.editorSession).links,{})
 assert.doesNotMatch(text,/fieldResult|trackCredits|productRef|missingProviders|cachedCandidates|isrcConflicts|registrySignature/)
})

test('committed association survives cancelling a subsequent batch ISRC confirmation',async()=>{
 const {acquireBatch}=await import('../../../frontend/src/extensions/online_metadata_manager/editor-actions.js')
 const session={},pendingLinks=catalogSession(session).links,requests=[],calls=[];pendingLinks.apple='old'
 const result=await acquireBatch({albumId:'a',scope:'album',editorSession:session},{call:async(name,params)=>{calls.push([name,structuredClone(params)]);return calls.length===1?{missingProviders:['apple']}:{isrcConflicts:[{provider:'apple'}],results:{description:{source:'apple',productRef:'new',meta:{description:'new'}}}}},request:async(mount,context)=>{requests.push(mount);return mount===Mount.ALBUM_META_IDENTIFIERS?{committedLinks:{apple:'new'}}:false}})
 assert.deepEqual(result,{committedLinks:{apple:'new'}});assert.deepEqual(requests,[Mount.ALBUM_META_IDENTIFIERS,BATCH_CONFIRM_MOUNT]);assert.deepEqual(calls[1][1].pendingLinks,{});assert.deepEqual(pendingLinks,{apple:'old'})
})

test('native Qobuz association opens the known album without search or automatic save',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue')
 for(const variant of ['native','saved','pending-unlink','unverified']){
  let mount,dispose;const calls=[],events=[];const id='q-native',saved='q-saved'
  const context={albumId:'a',field:'identifiers',initialProvider:'apple',...(variant==='pending-unlink'?{pendingLinks:{qobuz:null}}:{})}
  const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,p)=>{
   calls.push({action,p});if(action==='metadata.context')return {artist:'A',album:'B',providers:['apple','qobuz'],links:variant==='saved'?{qobuz:saved}:{},...(variant==='unverified'?{}:{native:{qobuzId:id}})}
   if(action==='metadata.fetch')return {url:'https://play.qobuz.com/album/'+p.url,productRef:p.url,meta:{}}
   if(action==='metadata.associate')return {association:true,links:p.links}
   throw new Error('unexpected action '+action)
  }},'metadata,switchProvider,associationChanges,cancelAssociationSelection,acceptField')
  try{
   await mount();await vm.switchProvider('qobuz')
   assert.equal(calls.filter(c=>c.action==='metadata.search').length,0)
   assert.equal(calls.filter(c=>c.action==='metadata.associate').length,0)
   if(variant==='native'||variant==='saved'){
    const expected=variant==='native'?id:saved
    assert.equal(calls.filter(c=>c.action==='metadata.fetch').length,1)
    assert.equal(calls.at(-1).p.url,expected)
    assert.equal(vm.metadata.value.productRef,expected)
    assert.deepEqual(vm.associationChanges.value,variant==='native'?{qobuz:id}:{})
    if(variant==='native'){
     await vm.switchProvider('apple');await vm.switchProvider('qobuz')
     assert.equal(calls.filter(c=>c.action==='metadata.fetch').length,1)
     vm.cancelAssociationSelection();assert.deepEqual(vm.associationChanges.value,{})
     await vm.switchProvider('apple');await vm.switchProvider('qobuz')
     assert.equal(vm.metadata.value,null);assert.equal(calls.filter(c=>c.action==='metadata.fetch').length,1)
    }
   }else{assert.equal(vm.metadata.value,null);assert.equal(calls.filter(c=>c.action==='metadata.fetch').length,0)}
   assert.equal(catalogAudioSpec({audioQuality:['Hi-Res Lossless','Dolby Atmos']}),'Hi-Res Lossless · Dolby Atmos')
   assert.equal(catalogAudioSpec({codec:'FLAC',bits:24,rate:96000}),'FLAC 24 bit / 96000 Hz')
   assert.equal(catalogAudioSpec({rate:44100}),'44100 Hz');assert.equal(catalogAudioSpec({}),'')
  }finally{dispose()}
 }
 assert.match(text,/<ProductFacts v-if="!descriptor\.localSource" :item="metadata" :descriptor="descriptor" detail>/)
 assert.match(text,/<ProductFacts :item="c" :descriptor="descriptor"\/>/)
 assert.match(productFacts,/v-if="item.upc"[^>]*>UPC：\{\{item.upc\}\}/)
 assert.match(productFacts,/v-if="item.firstIsrc"[^>]*>首曲 ISRC：\{\{item.firstIsrc\}\}/)
})


test('completed preview reconciles an existing search match without labelling tied results or changing another tab',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[];let mount,dispose,finish
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:'apple'}}),defineEmits:()=>()=>{},dispatch:async(ext,action,p)=>{
  calls.push({action,p})
  if(action==='metadata.context')return {artist:'Artist',album:'Album',providers:['apple','qobuz'],links:{}}
  if(action==='metadata.search')return p.provider==='apple'?[{url:'a1',match:'best_guess'},{url:'a2'}]:[{url:'q1',match:'best_guess'}]
  if(p.url==='a1')return new Promise(resolve=>finish=resolve)
  return {url:p.url,productRef:p.url,match:'best_guess'}
 }},'provider,candidates,metadata,fetchMetadata,search,switchProvider')
 try{
  await mount();await vm.search();assert.equal(vm.candidates.value[0].match,'best_guess')
  const fetch=vm.fetchMetadata('a1');await vm.switchProvider('qobuz');await vm.search()
  finish({url:'a1',productRef:'a1',isrcConflicts:[{}]});await fetch
  assert.equal(vm.candidates.value[0].match,'best_guess')
  await vm.switchProvider('apple');assert.equal(vm.metadata.value.match,undefined);assert.equal(vm.candidates.value[0].match,undefined)
  await vm.fetchMetadata('a2');assert.equal(vm.metadata.value.match,'best_guess');assert.equal(vm.candidates.value[1].match,undefined)
  assert.equal(calls.some(c=>c.action==='metadata.associate'),false)
 }finally{dispose()}
})

test('standard editor has only the registered association action; disabling the plugin leaves manual save independent',async()=>{
  const text=await read('features/metadata/components/AlbumMetaDialog.vue'),calls=[],events=[],opened=[]
  const makeEditor=ids=>make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album_identifiers:{apple:{id:'123'}},album_meta:{meta:{description:'Keep'},sources:{description:'apple'}}}}),defineEmits:()=> (...args)=>events.push(args),useExtensions:()=>({actions:mount=>registeredActions(ids,mount),open:(...args)=>opened.push(args)}),api:async(...args)=>{calls.push(args);return args[2]}},'associationActions,editAssociation,save,edit')
  const active=makeEditor(['online_metadata_manager']);assert.equal(active.associationActions.value.length,1);active.editAssociation(active.associationActions.value[0]);assert.equal(opened.length,1);assert.equal(opened[0][1].field,undefined);assert.equal(calls.length,0)
  const disabled=makeEditor([]);assert.deepEqual(disabled.associationActions.value,[]);disabled.edit('description','Manual');await disabled.save();assert.deepEqual(calls[0].slice(0,3),['/albums/a/meta','PUT',{meta:{description:'Manual'},sources:{description:'apple'},remove:[]}]);assert.doesNotMatch(text,/SavedIdentifiersDialog|openSavedAssociations|pendingLinks|unlink_expected|online_metadata_manager|productRef/)
  const merge=await read('features/library/components/TrackMergeDialog.vue');assert.doesNotMatch(merge,/SavedIdentifiersDialog/);assert.doesNotMatch(merge,/associationActions|identifier_conflicts|商品关联/)
  assert.equal(metadataSourceLabel('test-provider',[{value:'test-provider',label:'Registered label'}]),'Registered label');assert.equal(metadataSourceLabel('unknown'),'unknown');assert.equal(metadataSourceLabel('custom'),'自定义')
})

test('adopting a field uses the original panel transaction after that panel closes',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),panel=await read('extensions/shared/catalog/MetadataPanel.vue'),opened=[],calls=[],events=[];let mount,dispose
 const editor=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album_identifiers:{}}}),defineEmits:()=> (...args)=>events.push(args),useExtensions:()=>({actions:mount=>registeredActions(['online_metadata_manager'],mount),open:(...args)=>opened.push(args)}),api:async()=>{throw Error('standard PUT must not receive online links')}},'actions,fetchField,save,draft,error')
 editor.fetchField('description',editor.actions.value.description[0]);const [,context,accept]=opened[0]
 const ui=make(panel,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context}),defineEmits:()=> (event,result)=>{if(event==='result')accept(result)},dispatch:async(ext,action,params,signal)=>{calls.push({ext,action,params,signal});if(action===MetadataAction.CONTEXT)return {artist:'A',album:'B',providers:['apple','mora','qobuz','ototoy'],links:{}};if(action===MetadataAction.FETCH)return {url:'123',productRef:'123',meta:{description:'Intro'}};if(action===MetadataAction.SAVE)return {meta:params.meta,sources:params.sources,identifiers:{apple:{id:'123'}}};throw Error('unexpected action')}},'fetchMetadata,acceptField')
 await mount();await ui.fetchMetadata('123');await ui.acceptField();assert.equal(editor.draft.value.description,'Intro');assert.equal(calls.filter(c=>c.action===MetadataAction.SAVE).length,0);dispose();await editor.save();const c=calls.at(-1);assert.equal(c.ext,'online_metadata_manager');assert.equal(c.action,MetadataAction.SAVE);assert.equal(c.signal.aborted,false);assert.deepEqual(c.params,{albumId:'a',meta:{description:'Intro'},sources:{description:'apple'},remove:[],expected_identifiers:{},links:{apple:'123'}});assert.equal(events.at(-1)[0],'saved')
})

test('existing association panel unlinks a saved-only provider without network lookup or a second dialog',async()=>{
  const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[],snapshot={unknown:{id:'123'}};let mount,dispose
  const vm=make(text,{ref,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'old',field:'identifiers'}}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,params)=>{calls.push({ext,action,params});if(action===MetadataAction.CONTEXT)return {artist:'A',album:'B',providers:[],links:{},identifiers:snapshot,storedOnlyProviders:['unknown'],storedOnlyDetails:{unknown:{title:'Remote album',artist:'Remote artist',fields:['description']}}};if(action===MetadataAction.ASSOCIATE)return {association:true,links:{unknown:null},identifiers:{}};throw Error('unexpected lookup')}},'provider,storedOnly,storedDetails,storedFields,savedLink,searchAll,fetchMetadata,unlink')
  try{await mount();assert.equal(vm.provider.value,'unknown');assert.equal(vm.storedOnly.value,true);assert.equal(vm.storedDetails.value.title,'Remote album');assert.deepEqual(vm.storedFields.value,['专辑介绍']);assert.equal(vm.savedLink('unknown'),'123');await vm.searchAll();await vm.fetchMetadata('456');assert.equal(calls.length,1);await vm.unlink();assert.deepEqual(calls.at(-1),{ext:'online_metadata_manager',action:MetadataAction.ASSOCIATE,params:{albumId:'old',field:'identifiers',links:{unknown:null},expectedIdentifiers:snapshot}});assert.deepEqual(events.at(-1)[1].committedIdentifiers,{})}finally{dispose()}
})

test('one draft can adopt different products for one provider, latest association wins',async()=>{
  const text=await read('features/metadata/components/AlbumMetaDialog.vue'),calls=[],opened=[],initial={apple:{id:'123',storefront:'jp'}},committed={...initial,mora:{url:'m'}}
  const vm=make(text,{ref,computed,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a',album_identifiers:initial}}),defineEmits:()=>()=>{},useExtensions:()=>({actions:mount=>registeredActions(['online_metadata_manager'],mount),open:(...args)=>opened.push(args)}),api:async(...args)=>{calls.push(args);return args[2]}},'applyEdits,draft,editorSession,error,editorContext,save')
  vm.applyEdits(stagedEditorResult(singleEditorResult('description','apple','123','Intro'),vm.editorSession,fixtureCommitters.get(vm.editorSession),initial),'album');assert.equal(vm.draft.value.description,'Intro')
  vm.applyEdits(stagedEditorResult(singleEditorResult('copyright','apple','456','Rights'),vm.editorSession,fixtureCommitters.get(vm.editorSession),initial),'album');assert.equal(vm.draft.value.copyright,'Rights');assert.equal(vm.draft.value.description,'Intro');assert.deepEqual(catalogSession(vm.editorSession).links,{apple:'456'});assert.equal(vm.error.value,'')
  editorResult.committedAssociation(vm.editorSession,{mora:'m'},committed);assert.equal(vm.editorContext().expectedIdentifiers,undefined)
  await vm.save();assert.deepEqual(calls.at(-1)[2].params.expected_identifiers,initial);assert.deepEqual(calls.at(-1)[2].params.links,{apple:'456'})
})

test('association panel commits replacement and unlink despite pending field edits',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[];let mount,dispose
 const old={apple:{id:'123'}},session={},ctx={albumId:'a',field:'identifiers',editorSession:session};catalogSession(session).links.apple='123'
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:ctx}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,p)=>{calls.push({action,p});if(action==='metadata.context')return {artist:'A',album:'B',providers:['apple'],links:{apple:'123'},identifiers:old};if(action==='metadata.fetch')return {url:p.url,productRef:p.url,meta:{}};return {association:true,links:p.links,identifiers:old}}},'commitAssociation,error,fetchMetadata')
 try{await mount();await vm.fetchMetadata('456');await vm.commitAssociation({apple:'456'});assert.equal(vm.error.value,'');assert.deepEqual(calls.at(-1).p,{albumId:'a',field:'identifiers',links:{apple:'456'},expectedIdentifiers:old});assert.deepEqual(catalogSession(session).links,{});catalogSession(session).links.apple='789';await vm.commitAssociation({apple:null});assert.deepEqual(calls.at(-1).p.links,{apple:null});assert.deepEqual(catalogSession(session).links,{});assert.equal(calls.filter(c=>c.action==='metadata.associate').length,2);assert.deepEqual(events.at(-1)[1].committedIdentifiers,old)}finally{dispose()}
})

test('source descriptions normalize the structured provider response for every metadata consumer',async()=>{
 const action=registeredActions(['online_metadata_manager'],Mount.ALBUM_META_SOURCES)[0]
 const response=await action.execute({}, {call:async()=>({providerDetails:details})})
 const normalized=normalizeMetadataSources(response)
 assert.deepEqual(normalized.providers.map(p=>p.value),details.map(p=>p.id))
 assert.deepEqual(normalized.fieldProviders,{})
 assert.equal(metadataSourceLabel('apple',response),'Apple Music')
 assert.equal(metadataSourceLabel('mora',response),'mora')
 assert.equal(metadataSourceLabel('qobuz',response),'Qobuz')
 assert.equal(metadataSourceLabel('apple'),'apple');assert.equal(metadataSourceLabel('other'),'other')
 assert.equal(metadataSourceLabel('apple',[{value:'apple',label:'Override'}]),'Override')
 assert.equal(metadataSourceLabel('apple',{fieldProviders:{}}),'apple')
 assert.deepEqual(normalizeMetadataSources({providers:{bad:true},fieldProviders:[]}),{providers:[],fieldProviders:{}})
 const summary=await read('features/metadata/components/AlbumMetaSummary.vue')
 const editor=await read('features/metadata/components/AlbumMetaDialog.vue')
 assert.match(summary,/sourceOptions\.value=normalizeMetadataSources\(data\)\.providers/)
 assert.match(editor,/suppliedSources\.value=normalizeMetadataSources\(data\)/)
 assert.match(summary,/Mount.ALBUM_META_SOURCES/);assert.doesNotMatch(summary,/settings\.get|dispatch\(|api\(/)
 const helper=await read('features/metadata/metadata-source-labels.js');assert.doesNotMatch(helper,/import\.meta\.glob|extensions\/catalog/)
 const vite=await readFile(new URL('../../../frontend/vite.config.js',import.meta.url),'utf8');assert.doesNotMatch(vite,/catalog\/presets/)
})

test('album description details dialog resolves source labels without render errors',async()=>{
 const text=await read('features/metadata/components/AlbumMetaSummary.vue')
 const response={providers:[{value:'apple',label:'Apple Music'}],fieldProviders:{}}
 const action={id:'album-meta-sources'}
 const watchers=[]
 const vm=make(text,{
  ref,watch:(source,callback)=>{watchers.push(callback)},nextTick:async()=>{},
  onMounted:()=>{},onBeforeUnmount:()=>{},
  defineProps:()=>({description:'Album description',source:'apple',name:'Album'}),
  useExtensions:()=>({actions:mount=>mount===Mount.ALBUM_META_SOURCES?[action]:[],invoke:async()=>response})
 },'sourceName,sourceOptions')
 await watchers[0](true,undefined,()=>{})
 assert.deepEqual(vm.sourceOptions.value,response.providers)
 assert.equal(vm.sourceName(),'Apple Music')
})

test('album editor and Metadata Manager settings share accessible UiTabs and preserve their own selection behavior',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),settings=await read('extensions/online_metadata_manager/MetadataSettings.vue'),shared=await read('shared/ui/UiTabs.vue'),calls=[],focus=[],commits=[]
 const vm=make(text,{ref,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'a'}}),defineEmits:()=>()=>{},useExtensions:()=>null,api:async(...args)=>{calls.push(args);return []}},'tab,switchTab,tabs,trackLoaded,draft,edit,setTokenEditor,busy')
 assert.match(shared,/role="tablist"[\s\S]*?role="tab"[\s\S]*?:aria-selected="modelValue===item.id"[\s\S]*?:aria-controls="idPrefix\+'-panel-'\+item.id"/)
 for(const [source,prefix,ids,select] of [[text,'album-meta',['album','tracks'],'switchTab'],[settings,'mm',['profile','providers'],'selectTab']]){
  assert.match(source,new RegExp(`<UiTabs[^>]*id-prefix="${prefix}"[^>]*@update:model-value="${select}"`))
  assert.doesNotMatch(source,/function tabKey\(/)
  for(const id of ids)assert.match(source,new RegExp(`id="${prefix}-panel-${id}" role="tabpanel" aria-labelledby="${prefix}-tab-${id}"`))
 }
 assert.match(shared,/\.ui-tab\[aria-selected=true\][^{]*\{[^}]*border-bottom-color:var\(--accent\)/)
 vm.setTokenEditor('album-genre',{commit:()=>{commits.push(true);vm.edit('genre',['Rock'])}})
 const props={items:vm.tabs,get disabled(){return vm.busy.value}}
 const tabs=make(shared,{defineProps:()=>props,defineEmits:()=> (event,id)=>{assert.equal(event,'update:modelValue');vm.switchTab(id)}},'tabKey,selectTab')
 function key(key,index){let prevented=false;tabs.tabKey({key,preventDefault:()=>prevented=true,currentTarget:{parentElement:{children:[{focus:()=>focus.push('album')},{focus:()=>focus.push('tracks')}]}}},index);return prevented}
 assert.equal(key('ArrowRight',0),true);await new Promise(setImmediate);assert.equal(vm.tab.value,'tracks');assert.equal(vm.trackLoaded.value,true);assert.equal(calls.length,1);assert.deepEqual(vm.draft.value.genre,['Rock']);assert.equal(commits.length,1)
 assert.equal(key('Home',1),true);assert.equal(vm.tab.value,'album');assert.equal(key('End',0),true);assert.equal(vm.tab.value,'tracks');assert.equal(calls.length,1);assert.deepEqual(focus,['tracks','album','tracks'])
 vm.busy.value=true;assert.equal(key('ArrowLeft',1),false);tabs.selectTab('album');assert.equal(vm.tab.value,'tracks');assert.equal(key('Tab',1),false)
 const settingsVm=make(settings,{ref,onBeforeUnmount:()=>{},defineEmits:()=>()=>{},dispatch:async()=>({})},'tab,selectTab,visited,busy,providerDetails')
 settingsVm.providerDetails.value=[{id:'qobuz',settings:'qobuz'}];settingsVm.selectTab('provider:qobuz');assert.equal(settingsVm.tab.value,'provider:qobuz');assert.ok(settingsVm.visited.value.includes('provider:qobuz'));settingsVm.busy.value=true;settingsVm.selectTab('profile');assert.equal(settingsVm.tab.value,'provider:qobuz')
})


test('shared original metadata copy preserves complete JSON or JSONP even when collapsed',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),copied=[]
 const navigator={clipboard:{writeText:async raw=>copied.push(raw)}}
 const vm=make(text,{ref,onBeforeUnmount:()=>{},defineProps:()=>({context:{field:'identifiers',albumId:'a'}}),defineEmits:()=>()=>{},globalThis:{navigator},navigator},'setMetadata,copyMetadata,copyStatus')
 const payloads=['callback({"title":"日本語"});\n',' {"title":"中文","tracks":'+JSON.stringify(Array.from({length:3000},(_,i)=>({id:i,title:`曲目${i}`})))+'}\n','{"qobuz":"copyright ©"}']
 for(const raw of payloads){vm.setMetadata({raw});assert.equal(vm.copyStatus.value,'copy');await vm.copyMetadata();assert.equal(vm.copyStatus.value,'copied');assert.equal(copied.at(-1),raw)}
 vm.setMetadata({raw:''});await vm.copyMetadata();assert.equal(copied.length,3)
 assert.match(text,/<details><summary>原始元数据<\/summary><pre class="org-raw">\{\{metadata.raw\}\}<\/pre><\/details><button[^>]*class="org-raw-copy"[^>]*@click="copyMetadata"/)
 assert.match(text,/@click="downloadMetadata"/)
})

test('original metadata copy supports local HTTP fallback and reports actual failures',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue');const raw='callback({"a":"日本語"});\n';let selected,removed,restored,attached,result=true
 const input={style:{},select(){selected=this.value},setSelectionRange(a,b){assert.equal(a,0);assert.equal(b,raw.length)},remove(){removed=true}}
 const document={activeElement:{focus:()=>restored=true},createElement:tag=>{assert.equal(tag,'textarea');return input},execCommand:cmd=>{assert.equal(cmd,'copy');return result}}
 const navigator={clipboard:{writeText:async()=>{throw Error('blocked')}}}
 const vm=make(text,{ref,onBeforeUnmount:()=>{},defineProps:()=>({context:{field:'identifiers',albumId:'a'}}),defineEmits:()=>()=>{},globalThis:{navigator},navigator,document},'setMetadata,copyMetadata,copyStatus,top')
 vm.top.value={appendChild:node=>{assert.equal(node,input);attached=true}};vm.setMetadata({raw});await vm.copyMetadata()
 assert.equal(selected,raw);assert.ok(attached&&removed&&restored);assert.equal(vm.copyStatus.value,'copied')
 result=false;removed=restored=false;await vm.copyMetadata();assert.equal(vm.copyStatus.value,'copy failed');assert.ok(removed&&restored)
 delete navigator.clipboard;result=true;await vm.copyMetadata();assert.equal(vm.copyStatus.value,'copied')
})


test('catalog panel accepts a third caller without knowing its extension and preserves the deferred save signal',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[];let mount,dispose
 const session={},context={albumId:'a',field:'description',editorSession:session}
 const request=async(action,params,signal)=>{calls.push({action,params,signal});if(action===MetadataAction.CONTEXT)return {artist:'A',album:'B',providers:['apple'],providerDetails:details,preferredProvider:'apple',links:{}};if(action===MetadataAction.SEARCH)return [{url:'123'}];if(action===MetadataAction.FETCH)return {url:'123',meta:{description:'Intro'}};if(action===MetadataAction.SAVE)return {saved:true};throw Error('unexpected action')}
 const vm=make(text,{ref,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context,request}),defineEmits:()=> (...args)=>events.push(args)},'search,fetchMetadata,acceptField')
 await mount();await vm.search();await vm.fetchMetadata('123');await vm.acceptField()
 assert.deepEqual(calls.map(c=>c.action),[MetadataAction.CONTEXT,MetadataAction.SEARCH,MetadataAction.FETCH]);assert.ok(calls.every(c=>c.params.albumId==='a'&&!Object.hasOwn(c.params,'editorSession')))
 const result=events.find(([event])=>event==='result')[1];assert.deepEqual(setEdits(result).map(e=>e.value),['Intro']);const save=result.stage();dispose();assert.equal(calls[0].signal.aborted,true)
 const saveSignal=new AbortController().signal;assert.deepEqual(await save({meta:{description:'Intro'}},saveSignal,()=>assert.fail('wrong save route')),{saved:true});assert.equal(calls.at(-1).signal,saveSignal);assert.deepEqual(calls.at(-1).params,{albumId:'a',meta:{description:'Intro'},links:{apple:'123'},expected_identifiers:{}})
 assert.doesNotMatch(text.match(/<script setup>([\s\S]*?)<\/script>/)[1],/['"](?:online_metadata_manager|album_organizer)['"]|import\s+\{dispatch\}/)
})

test('each catalog consumer supplies its own request at its real component entry',async()=>{
 const fieldPanel=await read('extensions/online_metadata_manager/MetadataFieldPanel.vue'),association=await read('extensions/online_metadata_manager/AssociationPanel.vue'),organizer=await read('extensions/album_organizer/OrganizerDialog.vue'),index=await read('extensions/online_metadata_manager/index.js')
 const calls=[],dispatch=(...args)=>calls.push(args),signal=new AbortController().signal,params={albumId:'a'}
 for(const text of [fieldPanel,association]){
  const request=new Function('ID','dispatch','defineProps','defineEmits','ref',script(text)+'\nreturn request')(metadataID,dispatch,()=>({context:{}}),()=>()=>{},ref)
  request(MetadataAction.CONTEXT,params,signal);assert.deepEqual(calls.at(-1),['online_metadata_manager',MetadataAction.CONTEXT,params,signal]);assert.match(text,/<MetadataPanel[^>]*:request="request"/)
 }
 const call=new Function('ID','dispatch','defineProps','defineEmits','ref','computed','onMounted','onBeforeUnmount',script(organizer)+'\nreturn call')(organizerID,dispatch,()=>({context:{}}),()=>()=>{},ref,computed,()=>{},()=>{})
 call(MetadataAction.CONTEXT,params,signal);assert.deepEqual(calls.at(-1),['album_organizer',MetadataAction.CONTEXT,params,signal]);assert.match(organizer,/<MetadataPanel[^>]*:request="call"/)
 assert.match(index,/component:\(\)=>import\('\.\/MetadataFieldPanel\.vue'\)/);assert.doesNotMatch(index,/import\('\.\.\/shared\/catalog\/MetadataPanel\.vue'\)/)
})


test('provider settings report invalid manifests without dropping saved source policy or valid options',async()=>{
 const text=await read('extensions/online_metadata_manager/MetadataSettings.vue');let mount,dispose
 const profile={album:{description:['apple','mora']},track:{composer:['mora']}}
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,defineEmits:()=>()=>{},dispatch:async()=>({profile,fieldProviders:{album:{description:['apple']},track:{composer:['apple']}},providerDetails:[{id:'apple',label:'Apple',enabled:true}],providerErrors:{'mora.json':'invalid JSON'}})},'profile,providerDetails,providerErrors,chipOptions,options')
 await mount();assert.deepEqual(vm.providerDetails.value.map(p=>p.id),['apple']);assert.equal(vm.providerErrors.value['mora.json'],'invalid JSON');assert.equal(vm.chipOptions(vm.profile.value.album.description,1,'mora','album','description')[0].disabled,true);assert.deepEqual(vm.options('track','composer').map(p=>p.value),['apple']);assert.doesNotMatch(text,/p.available===false/);assert.match(text,/v-for="\(message,file\) in providerErrors"/);dispose()
})

test('local tag acquisition uses no product lookup or link and never clears missing tags',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[];let mount,dispose
 const rows=[{id:'a',matched:true,isrc:['Local'],fieldResult:{status:FieldStatus.AVAILABLE}},{id:'b',matched:false,isrc:[],fieldResult:{status:FieldStatus.MISSING}}]
 const vm=make(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'isrc'}}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,params)=>{calls.push({action,params});if(action===MetadataAction.CONTEXT)return {artist:'A',album:'B',providers:['tag'],preferredProvider:'tag',providerDetails:[{id:'tag',label:'标签',localSource:true,enabled:true,supportsField:true}],links:{}};if(action===MetadataAction.FETCH)return {url:null,trackField:'isrc',trackFieldSupported:true,trackCredits:rows};throw Error('unexpected product lookup')}},'acceptField,candidateField,descriptor')
 try{await mount();assert.equal(vm.descriptor.value.localSource,true);assert.equal(vm.candidateField.value,1);await vm.acceptField();const result=events.find(e=>e[0]==='result')[1];assert.deepEqual(result.links,{});assert.equal(result.edits.length,1);assert.equal(result.edits[0].source,'tag');assert.equal(result.edits[0].trackId,'a');assert.equal(result.stage(),undefined);assert.deepEqual(calls.map(c=>c.action),[MetadataAction.CONTEXT,MetadataAction.FETCH]);assert.equal(calls[1].params.url,undefined)}finally{dispose()}
 const result=editorResult.batchEditorResult('track',{results:{isrc:{source:'mora',productRef:'m',trackCredits:[{...rows[0],source:'tag',productRef:null},{...rows[1],id:'c',source:'mora',productRef:'m',matched:true,isrc:['Online'],fieldResult:{status:FieldStatus.AVAILABLE}},rows[1]]}}},{})
 assert.deepEqual(result.links,{mora:'m'});assert.deepEqual(clearIds(result),[]);assert.deepEqual(setEdits(result).map(e=>[e.trackId,e.source]),[['a','tag'],['c','mora']])
})

test('structured Credits are adopted whole, never clear missing candidates, and preserve independent composer',()=>{
 const credits={Composer:['鎖那'],Lyrics:['鎖那'],Adapter:['Earth, Wind & Fire']}
 const result=singleEditorResult('credits','apple','123',null,[{id:'a',credits}],['b'])
 assert.equal(result.edits.length,1)
 const edits=acceptedMetadataEdits(result,'track','credits',new Map([['a',{}],['b',{}]]))
 assert.deepEqual(edits[0].value,credits)
 assert.equal(edits[0].source,'apple')
 const row={meta:{composer:['Independent']},sources:{composer:'mora'}}
 trackDraft.editTrack(row,'credits',credits)
 assert.deepEqual(row.meta,{composer:['Independent'],credits})
 assert.notEqual(row.meta.credits.Composer,credits.Composer)
 assert.equal(trackValue.formatTrackValue(credits),'Composer: 鎖那\nLyrics: 鎖那\nAdapter: Earth, Wind & Fire')
 const batch=editorResult.batchEditorResult('track',{results:{credits:{source:'apple',productRef:'123',trackCredits:[{id:'a',matched:true,credits,fieldResult:{status:'available'}},{id:'b',matched:true,credits:{},fieldResult:{status:'missing'}}]}}},{})
 assert.equal(batch.edits.length,1)
 assert.deepEqual(batch.edits[0].value,credits)
})

test('refreshing a linked product enables explicit save, invalidates old Credits preview and preserves other platforms',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[];let mount,dispose,fresh=false,fail=false
 const session={},state=catalogSession(session),old={url:'123',trackField:'credits',trackCredits:[]},other={url:'m',meta:{description:'keep'}}
 const identifiers={apple:{id:'123'}}
 Object.assign(state.candidates,{apple:old,mora:other})
 const credits={Composer:['鎖那'],Lyrics:['鎖那']}
 const dispatch=async(ext,action,p)=>{
  calls.push({action,p});if(action===MetadataAction.CONTEXT)return {artist:'A',album:'B',providers:['apple','mora'],links:{apple:'123'},identifiers}
  if(action===MetadataAction.FETCH){
   if(p.refresh){if(fail)throw Error('refresh failed');fresh=true}
   return {url:'https://music.apple.com/jp/album/a/123',productRef:'123',cacheOrigin:p.refresh?'online':'cache',meta:{description:fresh?'fresh':'old'},...(p.field==='credits'?{trackField:'credits',trackFieldSupported:true,trackCredits:fresh?[{id:'song',matched:true,credits,fieldResult:{status:'available'}}]:[]}: {})}
  }
  if(action===MetadataAction.ASSOCIATE)return {association:true,links:p.links,identifiers}
  throw Error('unexpected action')
 }
 function panel(field){let mount,dispose;const vm=make(text,{ref,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field,editorSession:session,initialProvider:'apple'}}),defineEmits:()=> (...args)=>events.push(args),dispatch},'canAccept,canUnlink,actionStatus,fetchMetadata,acceptField,notice,metadata,cancelAssociationSelection,switchProvider');return {vm,mount,dispose}}
 const assoc=panel('identifiers'),vm=assoc.vm
 try{await assoc.mount();assert.equal(vm.canAccept.value,false);assert.equal(vm.canUnlink.value,true);assert.match(vm.actionStatus.value,/商品已关联/);assert.equal(state.candidates.apple,old)
 fail=true;await vm.fetchMetadata('123',true);assert.equal(vm.canAccept.value,false);assert.equal(state.candidates.apple,old)
 fail=false;await vm.fetchMetadata('123',true);assert.equal(vm.canAccept.value,true);assert.equal(vm.metadata.value.meta.description,'fresh');assert.match(vm.notice.value,/已刷新/);assert.match(vm.actionStatus.value,/待保存/);assert.equal(state.candidates.apple,undefined);assert.equal(state.candidates.mora,other)
 await vm.fetchMetadata('123');assert.equal(vm.canAccept.value,true)
 vm.cancelAssociationSelection();assert.equal(vm.canAccept.value,false)
 await vm.fetchMetadata('123');assert.equal(vm.canAccept.value,false)
 await vm.fetchMetadata('123',true);assert.equal(vm.canAccept.value,true)
 await vm.switchProvider('mora');await vm.switchProvider('apple');assert.equal(vm.canAccept.value,true)
 // Remove the unrelated new selection so this assertion exercises same-ID save alone.
 await vm.switchProvider('mora');vm.cancelAssociationSelection();await vm.switchProvider('apple')
 await vm.acceptField();assert.deepEqual(calls.at(-1).p,{albumId:'a',field:'identifiers',initialProvider:'apple',links:{apple:'123'},expectedIdentifiers:identifiers});assert.equal(events.at(-1)[1].notice,'关联已保存')
 }finally{assoc.dispose()}
 const field=panel('credits')
 try{await field.mount();assert.equal(field.vm.canAccept.value,true);await field.vm.acceptField();assert.deepEqual(events.at(-1)[1].edits,[{operation:EditOperation.SET,scope:'track',field:'credits',value:credits,source:'apple',trackId:'song'}])}finally{field.dispose()}
})

test('association submission exposes busy and errors at footer, rejects duplicate clicks and reports successful save',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),calls=[],events=[];let mount,dispose,finish,mode='wait'
 const vm=make(text,{ref,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:'apple'}}),defineEmits:()=> (...args)=>events.push(args),dispatch:async(ext,action,p)=>{
  calls.push({action,p});if(action===MetadataAction.CONTEXT)return {artist:'A',album:'B',providers:['apple'],links:{}}
  if(action===MetadataAction.FETCH)return {url:p.url,productRef:p.url,meta:{}}
  if(mode==='wait')return new Promise(resolve=>finish=resolve)
  if(mode==='fail')throw Error('保存冲突')
  return {association:true,links:p.links,identifiers:{apple:{id:p.links.apple}}}
 }},'canAccept,canUnlink,committing,actionStatus,fetchMetadata,acceptField,error')
 try{await mount();await vm.fetchMetadata('123');assert.equal(vm.canAccept.value,true);assert.match(vm.actionStatus.value,/1 个平台关联待保存/)
 const first=vm.acceptField();assert.equal(vm.committing.value,true);assert.equal(vm.canAccept.value,false);assert.match(vm.actionStatus.value,/提交关联/);await vm.acceptField();assert.equal(calls.filter(c=>c.action===MetadataAction.ASSOCIATE).length,1)
 finish({association:true});await first;assert.equal(vm.committing.value,false);assert.equal(vm.canAccept.value,true);assert.match(vm.actionStatus.value,/未收到有效确认/);assert.equal(events.filter(e=>e[0]==='result').length,0)
 mode='fail';await vm.acceptField();assert.equal(vm.actionStatus.value,'保存冲突');assert.equal(vm.canAccept.value,true)
 mode='ok';await vm.acceptField();assert.equal(events.at(-1)[0],'result');assert.equal(events.at(-1)[1].notice,'关联已保存');assert.deepEqual(events.at(-1)[1].committedLinks,{apple:'123'})
 }finally{dispose()}
})

test('all catalog field adoption and association buttons share eligibility and teleported dialogs show native disabled state',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue'),css=await read('shared/styles/runtime.css'),dialog=await read('shared/ui/UiDialog.vue'),association=await read('extensions/online_metadata_manager/AssociationPanel.vue'),field=await read('extensions/online_metadata_manager/MetadataFieldPanel.vue')
 assert.match(css,/(?:^|\})button:disabled\{cursor:default;opacity:\.45\}/);assert.doesNotMatch(css,/\.live-app button:disabled\{/)
 assert.match(dialog,/<Teleport to="body">/);assert.match(text,/:disabled="!canAccept" @click="acceptField"/);assert.match(text,/:disabled="!canAccept" @click="acceptYear"/);assert.match(text,/:disabled="!canUnlink" @click="unlink"/);assert.match(text,/class="org-action-status"[^>]*role="status"/)
 assert.match(association,/<UiDialog[^>]*:busy="busy"/);assert.match(field,/<UiDialog[^>]*:busy="busy"/)
 let mount,dispose;const calls=[]
 const vm=make(text,{ref,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'credits'}}),defineEmits:()=>()=>{},dispatch:async(ext,action,p)=>{calls.push(action);if(action===MetadataAction.CONTEXT)return {artist:'A',album:'B',providers:['apple'],links:{}};if(action===MetadataAction.FETCH)return null}},'fetchMetadata,canAccept,actionStatus,committing')
 try{await mount();assert.equal(vm.canAccept.value,false);assert.match(vm.actionStatus.value,/请选择商品/);await vm.fetchMetadata('123');assert.equal(vm.canAccept.value,false);assert.match(vm.actionStatus.value,/未收到有效响应/);assert.equal(vm.committing.value,false)}finally{dispose()}
})

test('provider tabs show one status during repeated refresh, parallel lookup and association submission',async()=>{
 const text=await read('extensions/shared/catalog/MetadataPanel.vue');let mount,dispose,finishFetch,finishSave,holdFetch=false,holdSave=false
 const vm=make(text,{ref,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'identifiers',initialProvider:'apple'}}),defineEmits:()=>()=>{},dispatch:async(ext,action,p)=>{
  if(action===MetadataAction.CONTEXT)return {artist:'A',album:'B',providers:['apple','mora'],links:{apple:'123',mora:'m'},identifiers:{apple:{id:'123'},mora:{id:'m'}}}
  if(action===MetadataAction.FETCH){if(holdFetch)await new Promise(resolve=>finishFetch=resolve);return {url:p.url,productRef:p.url,cacheOrigin:p.refresh?'online':'cache',meta:{}}}
  if(action===MetadataAction.ASSOCIATE){if(holdSave)await new Promise((resolve,reject)=>finishSave={resolve,reject});return {association:true,links:p.links,identifiers:{}}}
  throw Error('unexpected action')
 }},"pending,associationMode,associationChanges,local,canAccept,committing,fetchMetadata,acceptField,switchProvider,unlink,submittingProviders:typeof submittingProviders==='undefined'?undefined:submittingProviders")
 // Evaluate the actual Tab template's conditional chains against the live component state.
 const tab=text.match(/class="org-inline org-provider-tabs"[^\n]*/)[0]
 const branches=[...tab.matchAll(/<small v-(if|else-if)="([^"]+)" class="muted"> · ([^<]+)<\/small>/g)]
 assert.ok(branches.length>=3)
 function labels(p){let taken=false;const result=[];for(const [,kind,expr,label] of branches){if(kind==='if')taken=false;if(!taken&&new Function('p','pending','associationMode','associationChanges','local','submittingProviders',`return (${expr})`)(p,vm.pending.value,vm.associationMode,vm.associationChanges.value,vm.local.value,vm.submittingProviders?.value)){result.push(label);taken=true}}return result}
 try{
  await mount();assert.deepEqual(labels('apple'),['已关联']);assert.equal(vm.canAccept.value,false)
  await vm.fetchMetadata('123',true);assert.deepEqual(labels('apple'),['待保存']);assert.equal(vm.canAccept.value,true)
  holdFetch=true;const refresh=vm.fetchMetadata('123',true);assert.deepEqual(labels('apple'),['获取中…']);assert.deepEqual(labels('mora'),['已关联']);assert.equal(vm.canAccept.value,false)
  finishFetch();await refresh;holdFetch=false;assert.deepEqual(labels('apple'),['待保存']);assert.equal(vm.canAccept.value,true)
  await vm.switchProvider('mora');holdFetch=true;const other=vm.fetchMetadata('m',true);assert.deepEqual(labels('apple'),['待保存']);assert.deepEqual(labels('mora'),['获取中…']);finishFetch();await other;holdFetch=false
  assert.deepEqual(labels('mora'),['待保存']);holdSave=true
  const saving=vm.acceptField();assert.equal(vm.committing.value,true);assert.equal(vm.canAccept.value,false);assert.deepEqual(labels('apple'),['保存中…']);assert.deepEqual(labels('mora'),['保存中…']);finishSave.reject(Error('保存失败'));await saving
  assert.equal(vm.canAccept.value,true);assert.deepEqual(labels('apple'),['待保存']);assert.deepEqual(labels('mora'),['待保存'])
  const unlinking=vm.unlink();assert.deepEqual(labels('apple'),['待保存']);assert.deepEqual(labels('mora'),['保存中…']);finishSave.reject(Error('解除失败'));await unlinking
  assert.deepEqual(labels('mora'),['待保存']);const retry=vm.acceptField();assert.deepEqual(labels('apple'),['保存中…']);finishSave.resolve();await retry
 }finally{dispose()}
})

test('manual Credits edits preserve unrelated fields, punctuation, and source until actual change',()=>{
 const original={Composer:['Yuichi Ohno','増田敦'],Vocals:['reche'],Adapter:['Earth, Wind & Fire']}
 const t={meta:{credits:original,composer:['Independent']},sources:{credits:'apple',composer:'mora'},dirty:false}
 trackDraft.editCredits(t,trackValue.copyTrackValue(original));assert.equal(t.dirty,false);assert.equal(t.sources.credits,'apple')
 trackDraft.editCredits(t,{...original,Composer:['大野裕一','増田敦']});assert.equal(t.dirty,true);assert.equal(t.sources.credits,'custom')
 assert.deepEqual(t.meta,{credits:{...original,Composer:['大野裕一','増田敦']},composer:['Independent']});assert.equal(t.sources.composer,'mora');assert.deepEqual(original.Composer,['Yuichi Ohno','増田敦'])
 const {Vocals,...remaining}=t.meta.credits;trackDraft.editCredits(t,remaining);assert.equal(Object.hasOwn(t.meta.credits,'Vocals'),false)
 trackDraft.editCredits(t,{...remaining,Vocals:['reche']});assert.deepEqual(t.meta.credits.Vocals,['reche'])
 trackDraft.editCredits(t,{});assert.deepEqual(t.meta.credits,{});assert.equal(t.sources.credits,'custom')
})

function makeCreditsEditor(child,token,t){
 const editor=make(child,{ref,nextTick:async()=>{},defineProps:()=>({get modelValue(){return trackDraft.trackValues(t,'credits')},label:t.title}),defineEmits:()=> (event,value)=>{assert.equal(event,'update:modelValue');trackDraft.editCredits(t,value)},defineExpose:()=>{}},'rows,error,publish,setEditor,setRoleInput,updateNames,commit,addRole,removeRole,roleKey')
 function tokenFor(row){const props={get modelValue(){return row.names},label:row.role};const input=make(token,{ref,nextTick:async()=>{},defineProps:()=>props,defineEmits:()=> (event,names)=>editor.updateNames(row,names),defineExpose:()=>{}},'draft,commit,edit,remove,onKey');editor.setEditor(row.id,input);return input}
 return {editor,tokenFor}
}

test('Credits editor commits every role through existing Token inputs and album save, without changing other tracks',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),child=await read('features/metadata/components/CreditsEditor.vue'),token=await read('shared/ui/UiTokenInput.vue'),calls=[]
 const original={Composer:['Yuichi Ohno'],Vocals:['reche'],Drums:['比田井 修']}
 const rows=[{id:'a',title:'Song',saved_track_meta:{meta:{credits:original,composer:['Independent']},sources:{credits:'apple',composer:'mora'}}},{id:'b',title:'Other',saved_track_meta:{meta:{credits:{Lyricist:['鹿乃']}},sources:{credits:'mora'}}}]
 const vm=make(text,{ref,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'album',album:'Album'}}),defineEmits:()=>()=>{},useExtensions:()=>null,api:async(...args)=>{calls.push(args);return args[1]==='GET'?rows:args[2]}},'loadTracks,trackRows,switchTab,switchTrackField,toggleCreditsEdit,editingCredits,setTokenEditor,save,resetTrackField,clearAll,applyEdits')
 await vm.loadTracks();vm.switchTab('tracks');vm.switchTrackField('credits');const [a,b]=vm.trackRows.value
 vm.toggleCreditsEdit(a);assert.equal(vm.editingCredits.value,'a');assert.equal(a.dirty,false)
 const {editor,tokenFor}=makeCreditsEditor(child,token,a)
 const [composerRow,vocalsRow,drumsRow]=editor.rows.value
 const composer=tokenFor(composerRow),vocals=tokenFor(vocalsRow),drums=tokenFor(drumsRow);vm.setTokenEditor('a',editor)
 await composer.edit(0);composer.draft.value='大野裕一';vocals.draft.value='A & B';drums.remove(0);assert.deepEqual(drumsRow.names,[]);assert.ok(editor.rows.value.includes(drumsRow));drums.draft.value='New drummer'
 await vm.save();const payload=calls.at(-1)[2];assert.deepEqual(payload.track_changes,[{id:'a',meta:{credits:{Composer:['大野裕一'],Vocals:['reche','A & B'],Drums:['New drummer']}},sources:{credits:'custom'},remove:[]}]);assert.equal(b.dirty,false);assert.deepEqual(original,{Composer:['Yuichi Ohno'],Vocals:['reche'],Drums:['比田井 修']})
 assert.match(text,/<CreditsEditor v-if="currentField.type==='credits'&&editingCredits===t.id"/);assert.match(child,/<UiTokenInput/);assert.match(child,/@update:model-value="names=>updateNames\(row,names\)"/)
 // Switching away commits pending edits and unmounts the editor. Reset does not resurrect Credits.
 vocals.draft.value='Another';vm.switchTrackField('genre');assert.equal(vm.editingCredits.value,null);assert.deepEqual(a.meta.credits.Vocals,['reche','A & B','Another']);vm.setTokenEditor('a',null)
 vm.switchTrackField('credits');vm.toggleCreditsEdit(a);vm.resetTrackField(a);assert.equal(vm.editingCredits.value,null);assert.equal(Object.hasOwn(a.meta,'credits'),false)
 const replacement={Composer:['40mP'],Lyricist:['40mP']};vm.applyEdits({edits:[{operation:EditOperation.SET,scope:'track',field:'credits',trackId:'a',value:replacement,source:'mora'}]},'track','credits');assert.deepEqual(a.meta.credits,replacement);assert.equal(a.sources.credits,'mora')
 vm.toggleCreditsEdit(a);vm.toggleCreditsEdit(b);assert.equal(vm.editingCredits.value,'b');vm.clearAll();assert.equal(vm.editingCredits.value,null);assert.deepEqual(a.meta,{})
})

test('Credits roles can be added, renamed, deleted; invalid names never overwrite another role',async()=>{
 const child=await read('features/metadata/components/CreditsEditor.vue'),token=await read('shared/ui/UiTokenInput.vue')
 const t={title:'Song',meta:{credits:{Composer:['A'],Vocals:['B']}},sources:{credits:'apple'},dirty:false}
 const {editor,tokenFor}=makeCreditsEditor(child,token,t),[composer,vocals]=editor.rows.value
 assert.equal(editor.commit(),true);assert.equal(t.dirty,false);assert.equal(t.sources.credits,'apple')
 const voice=tokenFor(vocals);voice.draft.value='C';vocals.role='Composer';assert.equal(editor.commit(),false);assert.match(editor.error.value,/重复/);assert.deepEqual(t.meta.credits,{Composer:['A'],Vocals:['B']})
 vocals.role='  Lead Vocals  ';assert.equal(editor.commit(),true);assert.equal(editor.error.value,'');assert.deepEqual(t.meta.credits,{Composer:['A'],'Lead Vocals':['B','C']});assert.equal(t.sources.credits,'custom')
 await editor.addRole();const added=editor.rows.value.at(-1),names=tokenFor(added);names.draft.value='Earth, Wind & Fire';assert.equal(editor.commit(),false);assert.match(editor.error.value,/职责名称/)
 added.role='Guitar';assert.equal(editor.commit(),true);assert.deepEqual(t.meta.credits.Guitar,['Earth, Wind & Fire'])
 const before=trackValue.copyTrackValue(t.meta.credits);await editor.addRole();assert.equal(editor.commit(),true);assert.deepEqual(t.meta.credits,before)
 voice.draft.value='Pending';editor.removeRole(composer.id);assert.deepEqual(t.meta.credits,{'Lead Vocals':['B','C','Pending'],Guitar:['Earth, Wind & Fire']})
 editor.removeRole(vocals.id);editor.removeRole(added.id);assert.deepEqual(t.meta.credits,{});assert.equal(t.sources.credits,'custom')
 // An initially empty or absent Credits field is editable, with no empty overlay on opening.
 const empty={title:'Empty',meta:{},sources:{},dirty:false};const e=makeCreditsEditor(child,token,empty);await e.editor.addRole();assert.equal(e.editor.commit(),true);assert.equal(empty.dirty,false)
 const row=e.editor.rows.value[0];row.role='Producer';const input=e.tokenFor(row);input.draft.value='New';assert.equal(e.editor.commit(),true);assert.deepEqual(empty.meta.credits,{Producer:['New']})
})

test('invalid Credits draft blocks save and navigation; reset remains available and empty tracks can open',async()=>{
 const text=await read('features/metadata/components/AlbumMetaDialog.vue'),child=await read('features/metadata/components/CreditsEditor.vue'),token=await read('shared/ui/UiTokenInput.vue'),calls=[]
 const vm=make(text,{ref,onBeforeUnmount:()=>{},defineProps:()=>({album:{album_id:'album',album:'Album'}}),defineEmits:()=>()=>{},useExtensions:()=>null,api:async(...args)=>{calls.push(args);return args[1]==='GET'?[{id:'a',title:'Song',saved_track_meta:{meta:{credits:{Composer:['A']}},sources:{credits:'apple'}}},{id:'b',title:'Empty'}]:args[2]}},'loadTracks,trackRows,switchTab,switchTrackField,trackField,tab,toggleCreditsEdit,editingCredits,setTokenEditor,save,resetTrackField')
 await vm.loadTracks();vm.switchTab('tracks');vm.switchTrackField('credits');const [a,b]=vm.trackRows.value
 vm.toggleCreditsEdit(a);const {editor}=makeCreditsEditor(child,token,a);vm.setTokenEditor('a',editor);editor.rows.value[0].role=''
 await vm.save();assert.equal(calls.filter(c=>c[1]==='PUT').length,0);vm.switchTrackField('genre');assert.equal(vm.trackField.value,'credits');vm.switchTab('album');assert.equal(vm.tab.value,'tracks');vm.toggleCreditsEdit(b);assert.equal(vm.editingCredits.value,'a')
 vm.resetTrackField(a);assert.equal(vm.editingCredits.value,null);assert.equal(Object.hasOwn(a.meta,'credits'),false);vm.setTokenEditor('a',null);vm.toggleCreditsEdit(b);assert.equal(vm.editingCredits.value,'b')
 const actions=text.match(/<div class="track-meta-row-actions">([\s\S]*?)<\/div>/)[1];assert.match(actions,/<Pencil/);assert.match(actions,/<RotateCcw/);assert.doesNotMatch(actions,/hasTrackValue/)
})

import '../fixtures/metadata-catalog.mjs'
import {ID} from '../../../frontend/src/extensions/online_metadata_manager/index.js'
import {Mount,SettingsAction} from '../../../frontend/src/extensions/extension-contracts.js'
import {EditOperation} from '../../../frontend/src/features/metadata/metadata-editor.js'
import {ReleaseType,releaseTypes} from '../../../frontend/src/features/metadata/metadata-fields.js'
import {FieldStatus,MetadataAction} from '../../../frontend/src/extensions/shared/catalog/contracts.js'
import * as editorResult from '../../../frontend/src/extensions/shared/catalog/editor-result.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {albumFields,trackFields} from '../../../frontend/src/features/metadata/metadata-fields.js'
import {metadataFields} from '../../../frontend/src/extensions/shared/catalog/fields.js'
import {loadExtensions,registeredPages,registeredActions} from '../../../frontend/src/extensions/registry.js'
import {extensionEntries} from '../fixtures/extension-fixture.mjs'
await loadExtensions(await extensionEntries())

const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
const reactive=object=>new Proxy(object,{get(t,k){const v=t[k];return v&&typeof v==='object'&&Object.hasOwn(v,'value')?v.value:v},set(t,k,v){if(t[k]&&typeof t[k]==='object'&&Object.hasOwn(t[k],'value'))t[k].value=v;else t[k]=v;return true}})
const cacheSource=await readFile(new URL('../../../frontend/src/extensions/online_metadata_manager/cache-maintenance.js',import.meta.url),'utf8')
const {useCacheMaintenance,productKey}=new Function('ref','computed','reactive','watch','MetadataAction',cacheSource.replace(/^import .*\n/gm,'').replace(/^export /gm,'')+'\nreturn {useCacheMaintenance,productKey}')(ref,computed,reactive,()=>{},MetadataAction)
const confirmationSource=await readFile(new URL('../../../frontend/src/extensions/shared/catalog/isrc-confirmation.js',import.meta.url),'utf8')
const useIsrcConfirmation=new Function('ref',confirmationSource.replace(/^import .*\n/gm,'').replace('export function','function')+'\nreturn useIsrcConfirmation')(ref)
const src=file=>readFile(new URL('../../../frontend/src/'+file,import.meta.url),'utf8')
const script=text=>text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
function state(text,deps,names){deps={ID,Mount,SettingsAction,EditOperation,ReleaseType,releaseTypes,FieldStatus,MetadataAction,...editorResult,useIsrcConfirmation,useCacheMaintenance,productKey,albumFields,trackFields,metadataFields,...deps};if(text.includes('const send=props.request')){const props=deps.defineProps;deps.defineProps=()=>({...props(),request:(action,params,signal)=>deps.dispatch('online_metadata_manager',action,params,signal)})}return new Function(...Object.keys(deps),script(text)+'\nreturn {'+names+'}')(...Object.values(deps))}

test('metadata batch page is a navigable extension page and hidden when disabled',()=>{
 const [page]=registeredPages(['online_metadata_manager']);assert.equal(page.path,'/extensions/online_metadata_manager/batch');assert.equal(page.navigation,true);assert.deepEqual(registeredPages(['organizer']),[])
 assert.equal(registeredActions(['online_metadata_manager'],Mount.ALBUM_META_FIELD).length,1)
})

test('batch page filters without dropping selection, reuses association, previews subset, and stops between albums',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue'),calls=[],opened=[],library={revision:0};let mount,dispose,vm
 const album=(id,status,counts)=>({albumId:id,title:id,artist:'Artist',library_id:'r',source:'mora',status,counts,missing:{album:1,track:2},links:{},tracks:1})
 const albums=[album('a',{apple:'cached',mora:'cached',qobuz:'unbound'},{album:1,track:1}),album('b',{apple:'bound',mora:'cached',qobuz:'unbound'},{album:1,track:1}),album('c',{apple:'unbound',mora:'unbound',qobuz:'unbound'},{album:0,track:0})]
 const profile={album:{copyright:['apple']},track:{arranger:['mora']}}
 const dispatch=async(id,action,params)=>{calls.push({id,action,params});assert.equal(id,'online_metadata_manager');if(action.endsWith('.list'))return {albums,libraries:[{id:'r',name:'Library'}],profile};if(action.endsWith('.preview'))return {...albums.find(a=>a.albumId===params.albumId),fields:params.fields,signature:params.albumId+'-signed',writes:[{scope:'album',field:'copyright',value:'Rights',source:'apple'},{scope:'track',field:'arranger',trackId:'t',value:['A'],source:'mora'}],skipped:[]};if(action.endsWith('.apply')){vm.stop.value=true;return {counts:{album:0,track:1}}}throw Error('unexpected action')}
 vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,inject:()=>null,useExtensions:()=>({actions:m=>registeredActions(['online_metadata_manager'],m),open:(...a)=>opened.push(a)}),useLibrary:()=>library,dispatch},'rows,selected,tab,tabs,keyword,filtered,chosen,hiddenCount,toggle,association,preview,fields,toggleScope,totalWrites,execute,completed,stop,scopeExpanded,toggleScopeExpanded')
 await mount();assert.deepEqual(vm.selected.value,['a','b']);assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['a','b'])
 assert.equal(vm.tab.value,'fillable');assert.equal(vm.tabs.value[0].id,'fillable');vm.keyword.value='b';assert.equal(vm.chosen.value.length,2);assert.equal(vm.hiddenCount.value,1);vm.keyword.value='';vm.tab.value='all';assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['a','b','c']);vm.tab.value='unprocessed';assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['c'])
 vm.association(albums[0],'mora');assert.equal(opened[0][0].mount,'album.meta.identifiers');assert.equal(opened[0][1].initialProvider,'mora')
 await vm.preview();assert.equal(vm.totalWrites.value,4);assert.deepEqual(vm.scopeExpanded.value,{album:false,track:false})
 vm.toggleScopeExpanded('track');assert.equal(vm.scopeExpanded.value.track,true);assert.equal(vm.totalWrites.value,4)
 vm.toggleScope('album',false);assert.equal(vm.totalWrites.value,2);vm.toggleScopeExpanded('track');assert.equal(vm.scopeExpanded.value.track,false);assert.equal(vm.totalWrites.value,2)
 await vm.execute();const apply=calls.filter(c=>c.action.endsWith('.apply'));assert.equal(apply.length,1);assert.deepEqual(apply[0].params.applyFields,{album:[],track:['arranger']});assert.equal(apply[0].params.signature,'a-signed');assert.equal(vm.completed.value.stopped,true);assert.equal(vm.completed.value.track,1);assert.equal(library.revision,1);assert.deepEqual(vm.selected.value,['b']);dispose()
})

test('single field defaults to the preferred provider and keeps other supported platforms selectable',async()=>{
 const text=await src('extensions/shared/catalog/MetadataPanel.vue');let mount,dispose;const calls=[]
 const providers=['apple','mora','qobuz','ototoy']
 const providerDetails=providers.map(id=>({id,supportsField:['apple','qobuz'].includes(id)}))
 const vm=state(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'isrc'}}),defineEmits:()=>()=>{},dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'A',album:'B',providers,providerDetails,preferredProvider:'apple',links:{}}:[]}},'provider,providers,switchProvider,search')
 await mount();assert.equal(vm.provider.value,'apple');assert.deepEqual(vm.providers.value,['apple','qobuz']);await vm.switchProvider('qobuz');await vm.search();assert.equal(calls.at(-1).params.provider,'qobuz');dispose()
})


test('preview groups writes by scope, disc and stable track ID without changing the selected plan',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue')
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:()=>{},onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({})},'groupWrites,plans,fields,planned,totalWrites,totalSkipped,toggleField')
 const writes=[{scope:'album',field:'record_label',value:'Label',source:'mora'},
 {scope:'track',trackId:'a',disc:1,track:1,title:'Same',field:'producer',source:'mora'},
 {scope:'track',trackId:'a',disc:1,track:1,title:'Same',field:'release_date',value:['2020-01-01'],source:'apple'},
 {scope:'track',trackId:'b',disc:2,track:1,title:'Same',field:'producer',source:'mora'}]
 const original=JSON.stringify(writes)
 vm.plans.value=[{albumId:'a',signature:'unchanged',writes,skipped:[{scope:'track',trackId:'b',disc:2,track:1,title:'Same',field:'release_date',attempts:[{provider:'apple',reason:'未提供此字段'}]},{scope:'track',trackId:'a',disc:1,track:1,title:'Same',field:'producer',attempts:[{provider:'mora',reason:'未提供此字段'}]}]}];vm.fields.value={album:['record_label'],track:['producer','release_date']}
 const {groups}=vm.planned.value[0]
 assert.equal(groups.album.length,1);assert.equal(groups.trackCount,2);assert.equal(groups.writeCount,3)
 assert.deepEqual(groups.discs.map(d=>[d.disc,d.count,d.tracks.map(t=>t.id)]),[[1,2,['a']],[2,1,['b']]])
 assert.equal(groups.discs[0].tracks[0].writes.length,2)
 vm.toggleField('track','producer',false);assert.equal(vm.totalWrites.value,2);assert.equal(vm.planned.value[0].groups.trackCount,1)
 assert.equal(vm.planned.value[0].signature,'unchanged');assert.equal(JSON.stringify(writes),original)
 assert.equal(vm.totalSkipped.value,1);assert.equal(vm.planned.value[0].missingGroups.discs[0].disc,2);assert.match(text,/v-for="d in part.groups.discs"/);assert.match(text,/v-for="t in d.tracks"/)
 assert.equal(registeredActions(['online_metadata_manager'],Mount.ALBUM_META_FIELD).length,1)
})


test('album editor loads saved overlay and refreshes counts on save or close',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue'),requests=[],calls=[],library={revision:0}
 const saved={meta:{record_label:'Keep'},sources:{record_label:'mora'}}
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:()=>{},onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>library,query:p=>new URLSearchParams(p).toString(),api:async(path,method)=>{requests.push([path,method]);return {items:[{album_id:'a',album:'Album',albumartist:'Artist',source:'mora'}],album_meta:saved}},dispatch:async(id,action)=>{calls.push(action);return {albums:[],libraries:[],profile:{}}}},'editAlbum,editing,closeEditor,selected')
 await vm.editAlbum({albumId:'a'});assert.deepEqual(requests,[['/tracks?album=a&limit=1','GET']]);assert.equal(vm.editing.value.album_meta,saved);assert.equal(vm.editing.value.album_id,'a')
 await vm.closeEditor(true);assert.equal(vm.editing.value,null);assert.equal(library.revision,1);assert.equal(calls.length,1)
 await vm.editAlbum({albumId:'a'});await vm.closeEditor();assert.equal(library.revision,1);assert.equal(calls.length,2)
 assert.match(text,/<AlbumMetaDialog v-if="editing"/);assert.match(text,/<UiTabs[^>]*:items="navigationTabs"/)
})

test('successful batch writes consume selection; refresh prunes ineligible albums without reselecting and failures remain retryable',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue');let mount,dispose,vm
 const makeAlbum=(id,n)=>({albumId:id,title:id,artist:'A',library_id:'r',status:{fixture:'cached'},links:{},tracks:1,missing:{album:n,track:0},counts:{album:n,track:0}})
 let albums=Array.from({length:7},(_,i)=>makeAlbum(String(i+1),1));albums.push(makeAlbum('empty',0))
 const profile={album:{copyright:['fixture'],description:['fixture']},track:{}}
 let failure=false,refreshFails=false,applyCalls=[]
 const dispatch=async(_,action,params)=>{
  if(action.endsWith('.list')){if(refreshFails)throw Error('refresh failed');return {albums,libraries:[],profile,providerDetails:[{id:'fixture',label:'Custom',enabled:true}]}}
  if(action.endsWith('.preview'))return {...albums.find(a=>a.albumId===params.albumId),fields:params.fields,signature:'signed',writes:[{scope:'album',field:'copyright',value:'Rights',source:'fixture'}],skipped:[]}
  if(action.endsWith('.apply')){applyCalls.push(params.albumId);if(failure&&params.albumId==='7')throw Error('failed');albums=albums.map(a=>a.albumId===params.albumId?makeAlbum(a.albumId,0):a);return {counts:{album:1,track:0}}}
 }
 vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({revision:0}),dispatch},'selected,chosen,tab,keyword,shownSelectable,pageAll,pageMixed,toggle,preview,execute,closePreview,reload,completed,previewFields')
 await mount();vm.toggle(['7'],false);assert.equal(vm.chosen.value.length,6)
 await vm.preview();assert.deepEqual(vm.previewFields.value.album,['description','copyright']);await vm.execute();vm.closePreview();assert.equal(vm.chosen.value.length,0);assert.deepEqual(vm.selected.value,[]);assert.equal(applyCalls.length,6)
 vm.tab.value='all';vm.toggle(['1','7','empty'],true);assert.deepEqual(vm.selected.value,['7']);assert.equal(vm.pageAll.value,true)
 failure=true;await vm.preview();await vm.execute();vm.closePreview();assert.deepEqual(vm.selected.value,['7']);assert.equal(vm.completed.value.failed,1)
 failure=false;refreshFails=true;await vm.preview();await vm.execute();vm.closePreview();assert.deepEqual(vm.selected.value,[])
 refreshFails=false;await vm.reload();assert.deepEqual(vm.selected.value,[]);assert.equal(vm.shownSelectable.value.length,0);assert.equal(vm.pageAll.value,false)
 // External edits or a changed source policy can remove eligibility during reload.
 albums=[makeAlbum('8',1),makeAlbum('9',1)];await vm.reload();vm.toggle(['8','9'],true);albums=[makeAlbum('8',0)];await vm.reload();assert.deepEqual(vm.selected.value,[]);dispose()
})

test('four progress tabs use cache or saved evidence and retain selections',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue');let mount
 const album=(id,status,fillable,missing)=>({albumId:id,title:id,artist:'Artist',status,counts:{album:fillable,track:0},missing:{album:missing,track:0}})
 let albums=[album('fillable',{apple:'cached'},1,2),album('blocked',{apple:'cached'},0,2),album('unlinked',{},0,1),album('manual',{},0,0),album('read-error',{apple:'error'},0,0),album('tag',{apple:'bound'},1,1)]
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({}),dispatch:async()=>({albums,libraries:[],profile:{}})},'tab,tabs,filtered,keyword,selected,shownSelectable,toggle,reload')
 const ids=()=>vm.filtered.value.map(a=>a.albumId)
 await mount();assert.deepEqual(vm.tabs.value.map(t=>[t.id,t.label,t.n]),[['fillable','可补全',2],['unprocessed','未处理',2],['processed','已处理',2],['all','全部专辑',6]])
 assert.deepEqual(ids(),['fillable','tag']);assert.deepEqual(vm.selected.value,['fillable','tag'])
 vm.tab.value='processed';assert.deepEqual(ids(),['blocked','manual']);assert.equal(vm.shownSelectable.value.length,0);vm.toggle(ids(),true);assert.deepEqual(vm.selected.value,['fillable','tag'])
 vm.tab.value='unprocessed';assert.deepEqual(ids(),['unlinked','tag']);vm.keyword.value='unlinked';assert.deepEqual(ids(),['unlinked']);vm.keyword.value=''
 albums=albums.map(a=>a.albumId==='fillable'?album('fillable',{apple:'cached'},0,0):a)
 await vm.reload();vm.tab.value='processed';assert.deepEqual(ids(),['fillable','blocked','manual']);assert.deepEqual(vm.selected.value,['tag'])
 assert.match(text,/<UiTabs class="batch-tabs"/)
 assert.doesNotMatch(text,/label:'已缓存'|label:'未缓存'/)
})

test('Partial and original product check tabs search all albums and preserve selection',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue');let mount
 const album=(id,partial,n=0,extra={})=>({albumId:id,title:id,artist:'Artist',partial,tracks:2,remoteTrackCount:partial?3:2,status:{apple:'cached'},counts:{album:n,track:0},missing:{album:n,track:0},...extra})
 let albums=[album('partial-fillable',true,1),album('partial-completed',true,0,{originalProductDifferences:[{field:'rate',original:96000,linked:44100}]}),album('complete',false,1),album('unknown',false,0,{originalProductErrors:{mora:'failure'}})]
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({}),dispatch:async()=>({albums,libraries:[],profile:{}})},'tab,tabs,checks,filtered,keyword,selected,shownSelectable,reload')
 const ids=()=>vm.filtered.value.map(a=>a.albumId)
 await mount();vm.tab.value='partial';assert.deepEqual(ids(),['partial-fillable','partial-completed']);assert.equal(vm.checks.value.find(t=>t.id==='partial').n,2)
 assert.deepEqual(vm.shownSelectable.value.map(a=>a.albumId),['partial-fillable']);assert.deepEqual(vm.selected.value,['partial-fillable','complete'])
 vm.keyword.value='completed';assert.deepEqual(ids(),['partial-completed']);vm.keyword.value='';vm.tab.value='processed';assert.deepEqual(ids(),['partial-completed','unknown'])
 albums=albums.map(a=>a.albumId==='partial-fillable'?{...a,partial:false,tracks:3}:a)
 await vm.reload();vm.tab.value='partial';assert.deepEqual(ids(),['partial-completed']);assert.equal(vm.checks.value.find(t=>t.id==='partial').n,1)
 vm.tab.value='originalProduct';assert.deepEqual(ids(),['partial-completed']);assert.equal(vm.checks.value.find(t=>t.id==='originalProduct').n,1);vm.tab.value='fillable';assert.deepEqual(ids(),['partial-fillable','complete']);assert.deepEqual(vm.selected.value,['partial-fillable','complete'])
 assert.match(text,/tab==='partial'[^>]*>[^<]*{{a.remoteTrackCount}}/);assert.match(text,/p.originalProductDifferences/);assert.match(text,/p.originalProductErrors/)
})

test('failed original-product checks remain visible as failures even when difference filters exclude them',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue')
 const base={status:{mora:'cached'},counts:{album:0,track:0},missing:{album:0,track:0}}
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:()=>{},onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({})},'rows,tab,keyword,filtered,checks,originalErrorCount,showAllChecks')
 vm.rows.value=[{...base,albumId:'failed',title:'Failed',originalProductErrors:{mora:'failure'}},{...base,albumId:'different',title:'Different',originalProductDifferences:[{field:'rate'}]},{...base,albumId:'clean',title:'Clean'}]
 vm.tab.value='originalProduct'
 assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['different'])
 assert.equal(vm.checks.value.find(t=>t.id==='originalProduct').n,1)
 assert.equal(vm.originalErrorCount.value,1)
 vm.keyword.value='Different';vm.showAllChecks()
 assert.equal(vm.tab.value,'all');assert.equal(vm.keyword.value,'')
 assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['failed','different','clean'])
 assert.match(text,/v-if="originalErrorCount"[^>]*role="alert"/)
 assert.match(text,/v-if="cacheErrorCount"[^>]*role="alert"[\s\S]*?@click="showAllChecks"/)
 assert.match(text,/v-if="isrcErrorCount"[^>]*role="alert"[\s\S]*?@click="showAllChecks"/)
})

test('ISRC mismatch filters albums independently of cache and refreshes after edits',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue');let mount
 const album=(id,n,status='unbound',fillable=0)=>({albumId:id,title:id,artist:'Artist',isrcMismatchCount:n,tagIsrcMismatchCount:n,status:{apple:status},counts:{album:fillable,track:0},missing:{album:1,track:0}})
 let albums=[album('different',2),album('cached-different',1,'cached',1),album('same',0,'cached'),album('unknown',0)]
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({}),dispatch:async()=>({albums,libraries:[],profile:{}})},'tab,checks,filtered,keyword,selected,shownSelectable,reload')
 const ids=()=>vm.filtered.value.map(a=>a.albumId)
 await mount();vm.tab.value='isrcMismatch';assert.deepEqual(ids(),['different','cached-different']);assert.equal(vm.checks.value.find(t=>t.id==='isrcMismatch').n,2)
 assert.deepEqual(vm.shownSelectable.value.map(a=>a.albumId),['cached-different']);assert.deepEqual(vm.selected.value,['cached-different'])
 vm.keyword.value='cached';assert.deepEqual(ids(),['cached-different']);vm.keyword.value='';vm.tab.value='fillable';assert.deepEqual(ids(),['cached-different']);vm.tab.value='isrcMismatch'
 albums=albums.map(a=>a.albumId==='different'?{...a,isrcMismatchCount:0,tagIsrcMismatchCount:0}:a)
 await vm.reload();assert.deepEqual(ids(),['cached-different']);assert.equal(vm.checks.value.find(t=>t.id==='isrcMismatch').n,1)
 assert.match(text,/tab==='isrcMismatch'[^>]*>[^<]*{{a.isrcMismatchCount}}/)
})

test('ISRC subfilters default to original versus saved and retain the union and platform views',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue');let mount
 const albums=[['tag',1,1,0],['remote',2,0,2],['both',1,1,1],['none',0,0,0]].map(([id,n,t,p])=>({albumId:id,title:id,isrcMismatchCount:n,tagIsrcMismatchCount:t,providerIsrcMismatchCount:p,status:{},counts:{album:0,track:0},missing:{album:0,track:0}}))
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({}),dispatch:async()=>({albums,libraries:[],profile:{}})},'tab,checks,filtered,isrcFilter,isrcFilterOptions,IsrcFilter')
 await mount();vm.tab.value='isrcMismatch';assert.equal(vm.checks.value.find(t=>t.id==='isrcMismatch').n,3)
 assert.deepEqual(vm.isrcFilterOptions.value.map(f=>f.n),[3,2,2]);assert.equal(vm.isrcFilter.value,vm.IsrcFilter.TAG);assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['tag','both'])
 vm.isrcFilter.value=vm.IsrcFilter.ALL;assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['tag','remote','both'])
 vm.isrcFilter.value=vm.IsrcFilter.PROVIDER;assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['remote','both'])
 vm.tab.value='all';assert.equal(vm.filtered.value.length,4)
 assert.match(text,/title="查看字段明细"[^>]*@click="preview\(\[a\]\)"/)
 assert.match(text,/p.isrcDiagnostics/);assert.match(text,/v-for="\(value,provider\) in t.providers"/)
})

test('batch preview shows selected product ISRC conflicts and waits for shared confirmation before any write',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue');let mount,dispose
 const calls=[],album={albumId:'a',title:'Album',status:{apple:'cached',mora:'cached'},counts:{album:2,track:0}}
 const conflict={provider:'apple',id:'t',title:'Song',disc:1,track:1,tagIsrc:'JPABC2512345',remoteIsrc:'USABC2512345'}
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({revision:0}),dispatch:async(_,action,params)=>{
   if(action.endsWith('.list'))return {albums:[album],libraries:[],profile:{album:{description:['apple'],record_label:['mora']},track:{}},providerDetails:[{id:'apple',label:'Apple Music',enabled:true}]}
   if(action.endsWith('.preview'))return {...album,fields:params.fields,signature:'signed',isrcConflicts:[conflict],writes:[{scope:'album',field:'description',source:'apple',value:'Intro'},{scope:'album',field:'record_label',source:'mora',value:'Label'}],skipped:[]}
   if(action.endsWith('.apply')){calls.push(params);return {counts:{album:1,track:0}}}
 }},'preview,execute,previewConflicts,isrcConflicts,finishIsrcConfirmation,toggleField,completed,confirming,closePreview')
 await mount();await vm.preview();assert.equal(vm.previewConflicts.value.length,1);assert.equal(vm.previewConflicts.value[0].albumTitle,'Album')
 const pending=vm.execute();assert.equal(vm.confirming.value,true);assert.equal(vm.isrcConflicts.value.length,1);assert.equal(calls.length,0)
 vm.finishIsrcConfirmation(false);await pending;assert.equal(calls.length,0);assert.equal(vm.completed.value,null)
 vm.toggleField('album','description',false);assert.equal(vm.previewConflicts.value.length,0);await vm.execute();assert.equal(calls.length,1);assert.equal(calls[0].confirmIsrc,undefined)
 await vm.preview([album]);const accepted=vm.execute();assert.equal(calls.length,1);vm.finishIsrcConfirmation(true);await accepted;assert.equal(calls.length,2);assert.equal(calls[1].confirmIsrc,true);assert.equal(calls[1].signature,'signed');dispose()
 assert.match(text,/v-if="previewConflicts.length"/);assert.match(text,/<IsrcConfirmDialog/);assert.doesNotMatch(text,/window\.confirm/)
})


test('batch provider columns retain enabled associations and report read failures',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue')
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:()=>{},onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({})},'providerDetails,providers,providerNames,rows,tabs,tab,filtered,cacheErrorCount,statusNames')
 vm.providerDetails.value=[{id:'apple',label:'Apple',enabled:true},{id:'mora',label:'mora',enabled:false,storedOnly:true},{id:'off',label:'Off',enabled:false}]
 assert.deepEqual(vm.providers.value,['apple','mora']);assert.equal(vm.providerNames.value.mora,'mora')
 const counts={album:0,track:0},missing={album:1,track:0}
 vm.rows.value=[{albumId:'broken',status:{apple:'error',mora:'error'},counts,missing},{albumId:'missing',status:{apple:'bound',mora:'unbound'},counts,missing},{albumId:'usable',status:{apple:'cached',mora:'error'},counts,missing}]
 assert.equal(vm.cacheErrorCount.value,2);assert.equal(vm.statusNames.error,'读取失败')
 assert.equal(vm.tabs.value.find(t=>t.id==='unprocessed').n,1)
 vm.tab.value='unprocessed';assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['missing'])
 vm.tab.value='all';assert.equal(vm.filtered.value.length,3)
 assert.match(text,/a\.cacheErrors\?\.\[p\]/)
 assert.match(text,/a\.storedIdentifiers\?\.\[p\]/)
})


test('batch distinguishes stored-only associations and ISRC failures from cache misses',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue')
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:()=>{},onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({})},'rows,tabs,cacheErrorCount,isrcErrorCount,storedAssociations,isProcessed')
 const counts={album:0,track:0},missing={album:0,track:0}
 const failed={albumId:'diagnostic',status:{apple:'cached',mora:'cached'},counts,missing,isrcErrors:{mora:'ISRC 比较失败'},storedIdentifiers:{ototoy:{id:'123'}}}
 const stored={albumId:'stored',status:{apple:'error'},counts,missing,storedIdentifiers:{apple:{id:'123'},ototoy:{id:'456'}}}
 vm.rows.value=[failed,stored]
 assert.deepEqual(vm.storedAssociations(failed),['ototoy']);assert.deepEqual(vm.storedAssociations(stored),['ototoy'])
 assert.equal(vm.isrcErrorCount.value,1);assert.equal(vm.cacheErrorCount.value,1)
 assert.equal(vm.tabs.value.find(t=>t.id==='processed').n,0)
 assert.equal(vm.isProcessed(failed),false)
 assert.match(text,/v-for="p in storedAssociations\(a\)"/);assert.match(text,/v-for="\(message,provider\) in p\.isrcErrors"/)
})


test('processing evidence distinguishes untouched, partial saved, cached, and failed albums',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue')
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:()=>{},onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({})},'rows,tabs,tab,filtered,isProcessed')
 const row=(albumId,missing,track=0,status={},extra={})=>({albumId,missing:{album:0,track:missing},counts:{album:0,track},status,hasSavedResult:false,...extra})
 vm.rows.value=[row('saved-tag',2,0,{}, {hasSavedResult:true}),row('manual-partial',3,0,{}, {hasSavedResult:true}),row('saved-online-no-cache',1,0,{}, {hasSavedResult:true}),row('pending-tag',1,1),row('no-result',2),row('raw-tag-only',2,2),row('tag-cache-error',0,0,{apple:'error'}),row('tag-isrc-error',0,0,{apple:'cached'},{isrcErrors:{apple:'failure'}}),row('online',2,0,{apple:'cached'}),row('old-online',1,0,{apple:'cached',mora:'error'}),row('fully-complete',0),row('new-opportunity',3,1,{}, {hasSavedResult:true}),row('original-check-error',2,0,{apple:'cached'},{originalProductErrors:{apple:'failure'}})]
 const ids=()=>vm.filtered.value.map(a=>a.albumId)
 vm.tab.value='processed';assert.deepEqual(ids(),['saved-tag','manual-partial','saved-online-no-cache','online','fully-complete','original-check-error'])
 vm.tab.value='unprocessed';assert.deepEqual(ids(),['pending-tag','no-result','raw-tag-only'])
 vm.tab.value='fillable';assert.deepEqual(ids(),['pending-tag','raw-tag-only','new-opportunity'])
 assert.deepEqual(vm.tabs.value.map(t=>t.n),[3,3,6,13])
 vm.rows.value=vm.rows.value.map(a=>a.albumId==='pending-tag'?{...a,hasSavedResult:true,counts:{album:0,track:0}}:a)
 vm.tab.value='processed';assert.ok(ids().includes('pending-tag'));vm.tab.value='unprocessed';assert.ok(!ids().includes('pending-tag'))
})


test('original product groups separate identity, audio and unmatched, and keep actual values together',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue')
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:()=>{},onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({})},'rows,tab,filtered,navigationTabs,originalFilter,originalFilterOptions,groupOriginal')
 const d=(trackId,field,original,linked)=>({provider:'mora',trackId,field,original,linked})
 const row=(albumId,originalProductDifferences)=>({albumId,title:albumId,status:{},counts:{album:0,track:0},missing:{album:1,track:0},originalProductDifferences})
 vm.rows.value=[row('winter',[d('a','product','5851990','45566511')]),row('fripSide',[d('b','product','17334290','39039914'),d('b','bits',24,16),d('b','rate',96000,44100)]),row('HIKARI',[d('c','product','19632685','19557886'),d('d','unmatched','19632700',null)]),row('clean',[])]
 vm.tab.value='originalProduct'
 assert.deepEqual(vm.originalFilterOptions.value.map(o=>o.n),[3,2,1,1]);assert.equal(vm.navigationTabs.value.length,6);assert.equal(vm.navigationTabs.value[4].id,"orphanCache")
 assert.deepEqual(vm.navigationTabs.value[5].options.map(o=>o.value),['partial','isrcMismatch','originalProduct'])
 for(const [type,ids] of [['all',['winter','fripSide','HIKARI']],['identity',['winter','HIKARI']],['audio',['fripSide']],['unmatched',['HIKARI']]]){vm.originalFilter.value=type;assert.deepEqual(vm.filtered.value.map(a=>a.albumId),ids)}
 const [group]=vm.groupOriginal(vm.rows.value[1]);assert.equal(group.type,'audio');assert.equal(group.values.length,3);assert.equal(group.values[0].linked,'39039914')
 assert.match(text,/difference.linked\?\?'—'/);assert.match(text,/groupOriginal\(p\)/)
 vm.tab.value='all';assert.equal(vm.filtered.value.length,4)
})


test('shared dropdown tab focuses the dropdown without activating a non-existent tab and selects a child view',async()=>{
 const text=await src('shared/ui/UiTabs.vue'),select=await src('shared/ui/UiSelect.vue')
 const props={items:[{id:'all',label:'全部'},{id:'checks',label:'检查项',options:[{value:'partial',label:'Partial'},{value:'originalProduct',label:'原商品差异 (13)'}]}],modelValue:'all',disabled:false},focus=[],changes=[]
 const vm=state(text,{defineProps:()=>props,defineEmits:()=> (name,id)=>{changes.push([name,id]);props.modelValue=id}},'tabKey,active,selectTab')
 const key=(key,index)=>{let prevented=false;vm.tabKey({key,preventDefault:()=>prevented=true,currentTarget:{parentElement:{children:props.items.map(t=>({focus:()=>focus.push(t.id)}))}}},index);return prevented}
 assert.equal(key('ArrowRight',0),true);assert.deepEqual(focus,['checks']);assert.deepEqual(changes,[])
 vm.selectTab('originalProduct');assert.equal(vm.active(props.items[1]),true);assert.equal(vm.active(props.items[0]),false)
 assert.equal(key('Home',1),true);assert.equal(props.modelValue,'all');assert.deepEqual(focus,['checks','all'])
 props.disabled=true;assert.equal(key('End',0),false);vm.selectTab('partial');assert.equal(props.modelValue,'all')
 assert.match(text,/<UiSelect v-if="item.options"/);assert.match(select,/selected\?\.label\|\|placeholder/);assert.match(select,/!e.defaultPrevented/)
})

test('cache selection is independent of album selection, spans filters and revalidates refreshed snapshots',async()=>{
 const products=Array.from({length:27},(_,i)=>({provider:i===26?'mora':'apple',ref:String(i),title:'Album '+i,label:i===26?'mora':'Apple',artist:'Artist',bytes:100,snapshotCount:1,signature:'sig'+i}));let current=products.slice(),cleaned,after=0
 const cache=useCacheMaintenance(async(action,params)=>{if(action===MetadataAction.CACHE_LIST)return {products:current,unverified:[]};assert.equal(action,MetadataAction.CACHE_CLEAN);cleaned=params.products;current=current.filter(r=>!cleaned.some(x=>productKey(x)===productKey(r)));return {products:cleaned.length,snapshots:cleaned.length,bytes:100*cleaned.length}},()=>true,async()=>after++)
 await cache.reload();assert.equal(cache.selected.length,0);assert.equal(cache.pages,2);cache.toggle(cache.shown,true);cache.page=1;cache.toggle(cache.shown,true);cache.provider='mora';assert.equal(cache.hiddenCount,26);cache.preview();assert.equal(cache.pendingTotals.products,27);assert.equal(cache.pendingTotals.snapshots,27);cache.cancel();assert.equal(cache.pending.length,0)
 current=current.map(r=>r.ref==='0'?{...r,signature:'changed'}:r);await cache.reload();assert.equal(cache.chosen.length,26);cache.preview();await cache.clean();assert.equal(after,1);assert.equal(cleaned.length,26);assert.ok(cleaned.every(x=>Object.keys(x).sort().join(',')==='provider,ref,signature'));assert.deepEqual(cache.rows.map(r=>r.ref),['0']);assert.equal(cache.selected.length,0)
})


test('unknown cache source remains selectable and sends the same signed product identity',async()=>{
 const demo={provider:'demo_fixture',ref:'demo-1',title:'',artist:'',label:'demo_fixture',reason:'来源配置不存在',bytes:100,snapshotCount:1,signature:'sig'};let current=[demo],cleaned
 const cache=useCacheMaintenance(async(action,params)=>{if(action===MetadataAction.CACHE_LIST)return {products:current,unverified:[]};cleaned=params.products;current=[];return {products:1,snapshots:1,bytes:100}},()=>true,async()=>{})
 await cache.reload();assert.equal(cache.selected.length,0);assert.ok(cache.providerOptions.some(p=>p.value==='demo_fixture'));cache.toggle(cache.shown,true);cache.preview();assert.equal(cache.pending[0].reason,demo.reason);await cache.clean();assert.deepEqual(cleaned,[{provider:'demo_fixture',ref:'demo-1',signature:'sig'}]);assert.equal(cache.rows.length,0)
})

test('cache navigation precedes checks without changing album progress tabs',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue')
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:()=>{},onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({})},'navigationTabs')
 assert.deepEqual(vm.navigationTabs.value.map(t=>t.id),['fillable','unprocessed','processed','all','orphanCache','checks'])
})


test('batch toolbar control typography stays uniform on mobile and tabs scroll without a bar',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue')
 const styles=text.split('<style scoped>')[1]
 const rules=selector=>[...styles.matchAll(/([^{}]+)\{([^{}]+)\}/g)].filter(m=>m[1].trim()===selector).map(m=>m[2])
 for(const selector of ['.batch-search :deep(input)','.batch-query :deep(.ui-select)']){
  const sizes=rules(selector).flatMap(rule=>[...rule.matchAll(/font-size:([^;]+)/g)].map(m=>m[1]))
  assert.deepEqual(sizes,['13px'])
 }
 assert.ok(rules('.batch-tabs').some(rule=>rule.includes('flex-wrap:nowrap')&&rule.includes('overflow-x:auto')&&rule.includes('scrollbar-width:none')))
 assert.ok(rules('.batch-tabs::-webkit-scrollbar').some(rule=>rule.includes('display:none')))
})

test('batch preview card conflicts are scoped to album and selected write providers, including duplicate album titles',async()=>{
 const text=await src('extensions/online_metadata_manager/MetadataBatchPage.vue')
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:()=>{},onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({})},'plans,planned,previewConflictPlans,previewConflicts,fields,providerDetails,toggleField')
 const write=(field,source)=>({scope:'album',field,source,value:'value'}),conflict=(provider,id)=>({provider,id,title:'Track '+id,disc:1,track:2,tagIsrc:'JPABC2512345',remoteIsrc:'USABC2512345'})
 const p=(albumId,writes,isrcConflicts)=>({albumId,title:'Same name',artist:albumId,writes,skipped:[],isrcConflicts})
 vm.providerDetails.value=[{id:'apple',label:'Apple Music',enabled:true},{id:'mora',label:'mora',enabled:true}]
 vm.plans.value=[p('a',[write('description','apple'),write('record_label','mora')],[conflict('apple','t1'),conflict('mora','t2')]),p('b',[write('description','apple')],[conflict('apple','t3')]),p('c',[write('description','apple')],[conflict('mora','t4')]),p('d',[],[conflict('apple','t5')])]
 vm.fields.value={album:['description','record_label'],track:[]}
 assert.deepEqual(vm.planned.value.map(p=>[p.albumId,p.conflicts.length]),[['a',2],['b',1],['c',0],['d',0]])
 assert.deepEqual(vm.previewConflictPlans.value.map(p=>p.albumId),['a','b']);assert.deepEqual(vm.previewConflicts.value.map(c=>[c.albumId,c.id,c.providerLabel]),[['a','t1','Apple Music'],['a','t2','mora'],['b','t3','Apple Music']])
 vm.toggleField('album','description',false);assert.deepEqual(vm.previewConflicts.value.map(c=>c.id),['t2']);assert.deepEqual(vm.previewConflictPlans.value.map(p=>p.albumId),['a'])
 vm.toggleField('album','record_label',false);assert.equal(vm.previewConflicts.value.length,0);assert.equal(vm.previewConflictPlans.value.length,0)
 vm.toggleField('album','description',true);assert.deepEqual(vm.previewConflicts.value.map(c=>c.id),['t1','t3'])
 assert.match(text,/batch-album-conflict':p\.conflicts\.length/);assert.match(text,/v-for="\(t,i\) in p\.conflicts"/);assert.match(text,/\{\{t\.tagIsrc\}\}/);assert.match(text,/\{\{t\.remoteIsrc\}\}/)
})

import {Mount,SettingsAction} from '../frontend/src/extension-contracts.js'
import {EditOperation} from '../frontend/src/metadata-editor.js'
import {ReleaseType,releaseTypes} from '../frontend/src/metadata-fields.js'
import {FieldStatus,MetadataAction} from '../frontend/src/extensions/shared/catalog/contracts.js'
import * as editorResult from '../frontend/src/extensions/shared/catalog/editor-result.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {albumFields,trackFields} from '../frontend/src/metadata-fields.js'
import {metadataFields} from '../frontend/src/extensions/shared/catalog/fields.js'
import {loadExtensions,registeredPages,registeredActions} from '../frontend/src/extensions/registry.js'
await loadExtensions()

const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
const confirmationSource=await readFile(new URL('../frontend/src/extensions/shared/catalog/isrc-confirmation.js',import.meta.url),'utf8')
const useIsrcConfirmation=new Function('ref',confirmationSource.replace(/^import .*\n/gm,'').replace('export function','function')+'\nreturn useIsrcConfirmation')(ref)
const src=file=>readFile(new URL('../frontend/src/'+file,import.meta.url),'utf8')
const script=text=>text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
function state(text,deps,names){deps={Mount,SettingsAction,EditOperation,ReleaseType,releaseTypes,FieldStatus,MetadataAction,...editorResult,useIsrcConfirmation,albumFields,trackFields,metadataFields,...deps};return new Function(...Object.keys(deps),script(text)+'\nreturn {'+names+'}')(...Object.values(deps))}

test('metadata batch page is a navigable extension page and hidden when disabled',()=>{
 const [page]=registeredPages(['metadata-manager']);assert.equal(page.path,'/extensions/metadata-manager/batch');assert.equal(page.navigation,true);assert.deepEqual(registeredPages(['organizer']),[])
 assert.equal(registeredActions(['metadata-manager'],'album.meta.arranger').length,1)
})

test('batch page filters without dropping selection, reuses association, previews subset, and stops between albums',async()=>{
 const text=await src('extensions/metadata-manager/MetadataBatchPage.vue'),calls=[],opened=[],library={revision:0};let mount,dispose,vm
 const album=(id,status,counts)=>({albumId:id,title:id,artist:'Artist',root:'r',source:'mora',status,counts,missing:{album:1,track:2},links:{},tracks:1})
 const albums=[album('a',{apple:'cached',mora:'cached',qobuz:'unbound'},{album:1,track:1}),album('b',{apple:'bound',mora:'cached',qobuz:'unbound'},{album:1,track:1}),album('c',{apple:'unbound',mora:'unbound',qobuz:'unbound'},{album:0,track:0})]
 const profile={album:{copyright:['apple']},track:{arranger:['mora']}}
 const dispatch=async(id,action,params)=>{calls.push({id,action,params});assert.equal(id,'metadata-manager');if(action.endsWith('.list'))return {albums,roots:[{id:'r',name:'Library'}],profile};if(action.endsWith('.preview'))return {...albums.find(a=>a.albumId===params.albumId),fields:params.fields,signature:params.albumId+'-signed',writes:[{scope:'album',field:'copyright',value:'Rights',source:'apple'},{scope:'track',field:'arranger',trackId:'t',value:['A'],source:'mora'}],skipped:[]};if(action.endsWith('.apply')){vm.stop.value=true;return {counts:{album:0,track:1}}}throw Error('unexpected action')}
 vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,inject:()=>null,useExtensions:()=>({actions:m=>registeredActions(['metadata-manager'],m),open:(...a)=>opened.push(a)}),useLibrary:()=>library,dispatch},'rows,selected,tab,tabs,keyword,filtered,chosen,hiddenCount,toggle,association,preview,fields,toggleScope,totalWrites,execute,completed,stop,scopeExpanded,toggleScopeExpanded')
 await mount();assert.deepEqual(vm.selected.value,['a','b']);assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['a','b'])
 assert.equal(vm.tab.value,'fillable');assert.equal(vm.tabs.value[0].id,'fillable');vm.keyword.value='b';assert.equal(vm.chosen.value.length,2);assert.equal(vm.hiddenCount.value,1);vm.keyword.value='';vm.tab.value='all';assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['a','b','c']);vm.tab.value='cached';assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['a','b'])
 vm.association(albums[0],'mora');assert.equal(opened[0][0].mount,'album.meta.identifiers');assert.equal(opened[0][1].initialProvider,'mora')
 await vm.preview();assert.equal(vm.totalWrites.value,4);assert.deepEqual(vm.scopeExpanded.value,{album:false,track:false})
 vm.toggleScopeExpanded('track');assert.equal(vm.scopeExpanded.value.track,true);assert.equal(vm.totalWrites.value,4)
 vm.toggleScope('album',false);assert.equal(vm.totalWrites.value,2);vm.toggleScopeExpanded('track');assert.equal(vm.scopeExpanded.value.track,false);assert.equal(vm.totalWrites.value,2)
 await vm.execute();const apply=calls.filter(c=>c.action.endsWith('.apply'));assert.equal(apply.length,1);assert.deepEqual(apply[0].params.applyFields,{album:[],track:['arranger']});assert.equal(apply[0].params.signature,'a-signed');assert.equal(vm.completed.value.stopped,true);assert.equal(vm.completed.value.track,1);assert.equal(library.revision,1);assert.deepEqual(vm.selected.value,['b']);dispose()
})

test('single field defaults to first configured provider without disabling other platforms',async()=>{
 const text=await src('extensions/shared/catalog/MetadataPanel.vue');let mount,dispose;const calls=[]
 const vm=state(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'arranger'}}),defineEmits:()=>()=>{},dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'A',album:'B',providers:['apple','mora','qobuz'],preferredProvider:'mora',links:{}}:[]}},'provider,providers,switchProvider,search')
 await mount();assert.equal(vm.provider.value,'mora');assert.deepEqual(vm.providers.value,['apple','mora','qobuz']);await vm.switchProvider('qobuz');await vm.search();assert.equal(calls.at(-1).params.provider,'qobuz');dispose()
})


test('preview groups writes by scope, disc and stable track ID without changing the selected plan',async()=>{
 const text=await src('extensions/metadata-manager/MetadataBatchPage.vue')
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:()=>{},onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({})},'groupWrites,plans,fields,planned,totalWrites,totalSkipped,toggleField')
 const writes=[{scope:'album',field:'record_label',value:'Label',source:'mora'},
 {scope:'track',trackId:'a',disc:1,track:1,title:'Same',field:'producer',value:['P'],source:'mora'},
 {scope:'track',trackId:'a',disc:1,track:1,title:'Same',field:'release_date',value:['2020-01-01'],source:'apple'},
 {scope:'track',trackId:'b',disc:2,track:1,title:'Same',field:'producer',value:['Q'],source:'mora'}]
 const original=JSON.stringify(writes)
 vm.plans.value=[{albumId:'a',signature:'unchanged',writes,skipped:[{scope:'track',trackId:'b',disc:2,track:1,title:'Same',field:'release_date',attempts:[{provider:'apple',reason:'未提供此字段'}]},{scope:'track',trackId:'a',disc:1,track:1,title:'Same',field:'producer',attempts:[{provider:'mora',reason:'未提供此字段'}]}]}];vm.fields.value={album:['record_label'],track:['producer','release_date']}
 const {groups}=vm.planned.value[0]
 assert.equal(groups.album.length,1);assert.equal(groups.trackCount,2);assert.equal(groups.writeCount,3)
 assert.deepEqual(groups.discs.map(d=>[d.disc,d.count,d.tracks.map(t=>t.id)]),[[1,2,['a']],[2,1,['b']]])
 assert.equal(groups.discs[0].tracks[0].writes.length,2)
 vm.toggleField('track','producer',false);assert.equal(vm.totalWrites.value,2);assert.equal(vm.planned.value[0].groups.trackCount,1)
 assert.equal(vm.planned.value[0].signature,'unchanged');assert.equal(JSON.stringify(writes),original)
 assert.equal(vm.totalSkipped.value,1);assert.equal(vm.planned.value[0].missingGroups.discs[0].disc,2);assert.match(text,/v-for="d in part.groups.discs"/);assert.match(text,/v-for="t in d.tracks"/)
 for(const key of ['producer','track_release_date'])assert.equal(registeredActions(['metadata-manager'],'album.meta.'+key).length,1)
})


test('album editor loads saved overlay and refreshes counts on save or close',async()=>{
 const text=await src('extensions/metadata-manager/MetadataBatchPage.vue'),requests=[],calls=[],library={revision:0}
 const saved={meta:{record_label:'Keep'},sources:{record_label:'mora'}}
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:()=>{},onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>library,query:p=>new URLSearchParams(p).toString(),api:async(path,method)=>{requests.push([path,method]);return {items:[{album_id:'a',album:'Album',albumartist:'Artist',source:'mora'}],album_meta:saved}},dispatch:async(id,action)=>{calls.push(action);return {albums:[],roots:[],profile:{}}}},'editAlbum,editing,closeEditor,selected')
 await vm.editAlbum({albumId:'a'});assert.deepEqual(requests,[['/tracks?album=a&limit=1','GET']]);assert.equal(vm.editing.value.album_meta,saved);assert.equal(vm.editing.value.album_id,'a')
 await vm.closeEditor(true);assert.equal(vm.editing.value,null);assert.equal(library.revision,1);assert.equal(calls.length,1)
 await vm.editAlbum({albumId:'a'});await vm.closeEditor();assert.equal(library.revision,1);assert.equal(calls.length,2)
 assert.match(text,/<AlbumMetaDialog v-if="editing"/);assert.doesNotMatch(text,/<UiSelect/)
})

test('successful batch writes consume selection; refresh prunes ineligible albums without reselecting and failures remain retryable',async()=>{
 const text=await src('extensions/metadata-manager/MetadataBatchPage.vue');let mount,dispose,vm
 const makeAlbum=(id,n)=>({albumId:id,title:id,artist:'A',root:'r',status:{fixture:'cached'},links:{},tracks:1,missing:{album:n,track:0},counts:{album:n,track:0}})
 let albums=Array.from({length:7},(_,i)=>makeAlbum(String(i+1),1));albums.push(makeAlbum('empty',0))
 const profile={album:{copyright:['fixture'],description:['fixture']},track:{}}
 let failure=false,refreshFails=false,applyCalls=[]
 const dispatch=async(_,action,params)=>{
  if(action.endsWith('.list')){if(refreshFails)throw Error('refresh failed');return {albums,roots:[],profile,providerDetails:[{id:'fixture',label:'Custom',enabled:true}]}}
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

test('completed tab requires usable cache and zero fillable counts; reload updates membership',async()=>{
 const text=await src('extensions/metadata-manager/MetadataBatchPage.vue');let mount
 const album=(id,status,albumCount,trackCount,missing=3)=>({albumId:id,title:id,artist:'Artist',root:'r',status:typeof status==='string'?{apple:status}:status,counts:{album:albumCount,track:trackCount},missing:{album:missing,track:missing},links:{},tracks:1})
 let albums=[album('album-only','cached',1,0),album('track-only','cached',0,2),album('both','cached',1,2),album('zero-cached','cached',0,0,0),album('zero-missing','cached',0,0),album('zero-bound','bound',0,0),album('zero-unbound','unbound',0,0),album('mixed-cached',{apple:'bound',mora:'cached',qobuz:'unbound'},0,0),album('mixed-no-cache',{apple:'bound',mora:'unbound',qobuz:'bound'},0,0),album('no-provider',{},0,0),album('unbound-no-missing','unbound',0,0,0)]
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({}),dispatch:async()=>({albums,roots:[],profile:{album:{},track:{}}})},'tab,tabs,filtered,keyword,chosen,selected,shownSelectable,filteredSelectable,toggle,reload')
 const ids=()=>vm.filtered.value.map(a=>a.albumId)
 await mount()
 assert.deepEqual(vm.tabs.value.map(t=>[t.id,t.label,t.n]),[['fillable','可补全',3],['cached','已缓存',6],['uncached','未缓存',5],['completed','已补全',3],['partial','Partial',0],['isrcMismatch','ISRC 不一致',0],['all','全部专辑',11]])
 assert.deepEqual(ids(),['album-only','track-only','both'])
 vm.tab.value='completed';assert.deepEqual(ids(),['zero-cached','zero-missing','mixed-cached']);assert.equal(vm.shownSelectable.value.length,0);assert.equal(vm.filteredSelectable.value.length,0)
 vm.toggle(ids(),true);assert.deepEqual(vm.selected.value,['album-only','track-only','both'])
 vm.keyword.value='zero-bound';assert.deepEqual(ids(),[]);vm.keyword.value='zero-cached';assert.deepEqual(ids(),['zero-cached']);vm.keyword.value=''
 vm.tab.value='cached';assert.deepEqual(ids(),['album-only','track-only','both','zero-cached','zero-missing','mixed-cached'])
 vm.tab.value='uncached';assert.deepEqual(ids(),['zero-bound','zero-unbound','mixed-no-cache','no-provider','unbound-no-missing']);assert.equal(vm.filteredSelectable.value.length,0);assert.equal(vm.shownSelectable.value.length,0)
 vm.keyword.value='zero-bound';assert.deepEqual(ids(),['zero-bound']);vm.keyword.value='zero-cached';assert.deepEqual(ids(),[]);vm.keyword.value=''
 vm.toggle(ids(),true);assert.deepEqual(vm.selected.value,['album-only','track-only','both'])
 assert.equal(vm.tabs.value.find(t=>t.id==='cached').n+vm.tabs.value.find(t=>t.id==='uncached').n,albums.length)
 vm.tab.value='all';assert.equal(ids().length,11)
 albums=albums.map(a=>a.albumId==='album-only'?album('album-only','cached',0,0,0):a.albumId==='zero-bound'?album('zero-bound','cached',0,1):a.albumId==='zero-unbound'?album('zero-unbound','cached',0,0):a.albumId==='zero-cached'?album('zero-cached','bound',0,0):a)
 await vm.reload();vm.tab.value='completed';assert.deepEqual(ids(),['album-only','zero-missing','zero-unbound','mixed-cached']);assert.deepEqual(vm.selected.value,['track-only','both']);assert.equal(vm.tabs.value.find(t=>t.id==='completed').n,4)
 vm.tab.value='uncached';assert.deepEqual(ids(),['zero-cached','mixed-no-cache','no-provider','unbound-no-missing']);assert.equal(vm.tabs.value.find(t=>t.id==='uncached').n,4);assert.equal(vm.tabs.value.find(t=>t.id==='cached').n,7)
 assert.match(text,/\.batch-tabs\{display:grid;grid-template-columns:repeat\(7,minmax\(0,1fr\)\)/)
 assert.match(text,/aria-label="专辑筛选"/);assert.doesNotMatch(text,/label:'已关联'|tab.value==='bound'/)
})


test('Partial is independent of metadata completion and preserves selection on refresh',async()=>{
 const text=await src('extensions/metadata-manager/MetadataBatchPage.vue');let mount
 const album=(id,partial,n=0)=>({albumId:id,title:id,artist:'Artist',partial,tracks:2,remoteTrackCount:partial?3:2,status:{apple:'cached'},counts:{album:n,track:0}})
 let albums=[album('partial-fillable',true,1),album('partial-completed',true),album('complete',false,1),{...album('unknown',false),remoteTrackCount:null,status:{apple:'bound'}}]
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({}),dispatch:async()=>({albums,roots:[],profile:{}})},'tab,tabs,filtered,keyword,selected,shownSelectable,reload')
 const ids=()=>vm.filtered.value.map(a=>a.albumId)
 await mount();vm.tab.value='partial';assert.deepEqual(ids(),['partial-fillable','partial-completed']);assert.equal(vm.tabs.value.find(t=>t.id==='partial').n,2)
 assert.deepEqual(vm.shownSelectable.value.map(a=>a.albumId),['partial-fillable']);assert.deepEqual(vm.selected.value,['partial-fillable','complete'])
 vm.keyword.value='completed';assert.deepEqual(ids(),['partial-completed']);vm.keyword.value='';vm.tab.value='completed';assert.deepEqual(ids(),['partial-completed'])
 albums=albums.map(a=>a.albumId==='partial-fillable'?{...a,partial:false,tracks:3}:a)
 await vm.reload();vm.tab.value='partial';assert.deepEqual(ids(),['partial-completed']);assert.equal(vm.tabs.value.find(t=>t.id==='partial').n,1);assert.deepEqual(vm.selected.value,['partial-fillable','complete'])
 assert.match(text,/tab==='partial'[^>]*>[^<]*{{a.remoteTrackCount}}/)
})


test('ISRC mismatch filters albums independently of cache and refreshes after edits',async()=>{
 const text=await src('extensions/metadata-manager/MetadataBatchPage.vue');let mount
 const album=(id,n,status='unbound',fillable=0)=>({albumId:id,title:id,artist:'Artist',isrcMismatchCount:n,status:{apple:status},counts:{album:fillable,track:0}})
 let albums=[album('different',2),album('cached-different',1,'cached',1),album('same',0,'cached'),album('unknown',0)]
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({}),dispatch:async()=>({albums,roots:[],profile:{}})},'tab,tabs,filtered,keyword,selected,shownSelectable,reload')
 const ids=()=>vm.filtered.value.map(a=>a.albumId)
 await mount();vm.tab.value='isrcMismatch';assert.deepEqual(ids(),['different','cached-different']);assert.equal(vm.tabs.value.find(t=>t.id==='isrcMismatch').n,2)
 assert.deepEqual(vm.shownSelectable.value.map(a=>a.albumId),['cached-different']);assert.deepEqual(vm.selected.value,['cached-different'])
 vm.keyword.value='cached';assert.deepEqual(ids(),['cached-different']);vm.keyword.value='';vm.tab.value='uncached';assert.deepEqual(ids(),['different','unknown'])
 albums=albums.map(a=>a.albumId==='different'?{...a,isrcMismatchCount:0}:a)
 await vm.reload();vm.tab.value='isrcMismatch';assert.deepEqual(ids(),['cached-different']);assert.equal(vm.tabs.value.find(t=>t.id==='isrcMismatch').n,1)
 assert.match(text,/tab==='isrcMismatch'[^>]*>[^<]*{{a.isrcMismatchCount}}/)
})

test('ISRC subfilters count the union once and keep the existing detail entry',async()=>{
 const text=await src('extensions/metadata-manager/MetadataBatchPage.vue');let mount
 const albums=[['tag',1,1,0],['remote',2,0,2],['both',1,1,1],['none',0,0,0]].map(([id,n,t,p])=>({albumId:id,title:id,isrcMismatchCount:n,tagIsrcMismatchCount:t,providerIsrcMismatchCount:p,status:{},counts:{album:0,track:0}}))
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({}),dispatch:async()=>({albums,roots:[],profile:{}})},'tab,tabs,filtered,isrcFilter,isrcFilterOptions,IsrcFilter')
 await mount();vm.tab.value='isrcMismatch';assert.equal(vm.tabs.value.find(t=>t.id==='isrcMismatch').n,3)
 assert.deepEqual(vm.isrcFilterOptions.value.map(f=>f.n),[3,2,2]);assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['tag','remote','both'])
 vm.isrcFilter.value=vm.IsrcFilter.TAG;assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['tag','both'])
 vm.isrcFilter.value=vm.IsrcFilter.PROVIDER;assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['remote','both'])
 vm.tab.value='all';assert.equal(vm.filtered.value.length,4)
 assert.match(text,/title="查看字段明细"[^>]*@click="preview\(\[a\]\)"/)
 assert.match(text,/p.isrcDiagnostics/);assert.match(text,/v-for="\(value,provider\) in t.providers"/)
})

test('batch preview shows selected product ISRC conflicts and waits for shared confirmation before any write',async()=>{
 const text=await src('extensions/metadata-manager/MetadataBatchPage.vue');let mount,dispose
 const calls=[],album={albumId:'a',title:'Album',status:{apple:'cached',mora:'cached'},counts:{album:2,track:0}}
 const conflict={provider:'apple',id:'t',title:'Song',disc:1,track:1,tagIsrc:'JPABC2512345',remoteIsrc:'USABC2512345'}
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({revision:0}),dispatch:async(_,action,params)=>{
   if(action.endsWith('.list'))return {albums:[album],roots:[],profile:{album:{description:['apple'],record_label:['mora']},track:{}},providerDetails:[{id:'apple',label:'Apple Music',enabled:true}]}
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

test('batch audit entry preserves fill selection and independently audits selected or all albums',async()=>{
 const page=await src('extensions/metadata-manager/MetadataBatchPage.vue')
 assert.match(page,/class="batch-bottom-actions"[^\n]*批量审计[^\n]*预览补全/)
 assert.match(page,/<MetadataAudit v-if="auditOpen" :selected="chosen" :albums="rows"/)
 const text=await src('extensions/metadata-manager/MetadataAudit.vue'),calls=[],selected=[{albumId:'a',title:'A'}],albums=[...selected,{albumId:'b',title:'B'}];let mount,dispose
 const mock=Object.fromEntries(['audio','upc','isrc','tracks','date'].map(k=>[k,{status:k==='date'?'different':'same',items:[],counts:{}}]))
 const vm=state(text,{ref,computed,defineProps:()=>({selected,albums}),defineEmits:()=>()=>{},onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,dispatch:async(id,action,params)=>{calls.push([id,action,params.albumId]);return {albumId:params.albumId,title:params.albumId,artist:'Artist',sources:{apple:{status:'cached'}},dimensions:mock}}},'audit,scope,results,summary,visible,filter,progress,stop')
 await mount(); // mount starts the selected audit; await its microtask completion.
 await Promise.resolve()
 assert.deepEqual(calls,[['metadata-manager','metadata.audit','a']]);assert.equal(vm.summary.value.different,0)
 vm.scope.value='all';await vm.audit();assert.deepEqual(calls.map(r=>r[2]),['a','a','b']);assert.equal(vm.results.value.length,2)
 vm.filter.value='main';assert.equal(vm.visible.value.length,0);vm.filter.value='date';assert.equal(vm.visible.value.length,2)
 dispose();await vm.audit();assert.equal(calls.length,3)
 assert.doesNotMatch(text,/track_release_date|FILL_APPLY|metadata\.associate/)
})

test('audit retains shared controls and restores expandable album and per-item evidence lists',async()=>{
 const text=await src('extensions/metadata-manager/MetadataAudit.vue')
 const vm=state(text,{ref,computed,defineProps:()=>({selected:[],albums:[{albumId:'a'}]}),defineEmits:()=>()=>{},onMounted:()=>{},onBeforeUnmount:()=>{}},'scopeOptions,filterOptions,details,showAll,display,label,countsText')
 assert.deepEqual(vm.scopeOptions.value,[{value:'selected',label:'已选专辑 (0)',disabled:true},{value:'all',label:'全部专辑 (1)'}])
 assert.deepEqual(vm.filterOptions.map(x=>x.value),['all','main','coverage','audio','upc','isrc','tracks','date'])
 const d={counts:{same:1,different:1,na:1},items:[{id:'t1',status:'same',values:{apple:'A',local:'A'}},{id:'t2',status:'different',values:{qobuz:'B',local:'A',apple:'C'}},{id:'t3',status:'na',values:{}}]}
 assert.deepEqual(vm.details(d).map(i=>i.id),['t2']);vm.showAll.value=true;assert.equal(vm.details(d).length,3)
 assert.equal(vm.display({codec:'FLAC',bits:24,rate:96000,channels:2}),'FLAC / 24 bit / 96000 Hz / 2 ch')
 assert.equal(vm.display(null),'—');assert.equal(vm.label({sources:{apple:{label:'Apple Music JP'}}},'apple'),'Apple Music JP')
 assert.equal(vm.countsText(d),'一致 1 · 有差异 1 · 不适用 1')
 assert.doesNotMatch(text,/<select\b|<input[^>]*type="checkbox"|<table\b|audit-matrix|audit-album-row/)
 assert.match(text,/<UiSelect[^>]*v-model="scope"[^>]*:options="scopeOptions"/)
 assert.match(text,/<UiSelect[^>]*v-model="filter"[^>]*:options="filterOptions"/)
 assert.match(text,/<UiCheckbox v-model="showAll"/)
 assert.match(text,/<details v-for="a in visible"[^>]*class="audit-album"/)
 assert.match(text,/<details v-for="\[key,name\] in dimensions"[^>]*class="audit-dimension"/)
 assert.match(text,/<template v-for="\(value,p\) in item.values"[^>]*>[\s\S]*?<dt>{{label\(a,p\)}}<\/dt>[\s\S]*?<dd>/)
 for(const field of ['item.correspondence','item.editionDifference','item.differences','item.missing','s.reason'])assert.ok(text.includes(field))
 assert.match(text,/\.audit-item dl\{display:grid;grid-template-columns:/)
 assert.match(text,/\.audit-item dd\{[^}]*text-align:left/)
})

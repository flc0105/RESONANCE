import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {registeredPages,registeredActions} from '../frontend/src/extensions/registry.js'
const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
const src=file=>readFile(new URL('../frontend/src/'+file,import.meta.url),'utf8')
const script=text=>text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
function state(text,deps,names){return new Function(...Object.keys(deps),script(text)+'\nreturn {'+names+'}')(...Object.values(deps))}

test('metadata batch page is a navigable extension page and hidden when disabled',()=>{
 const [page]=registeredPages(['metadata-manager']);assert.equal(page.path,'/extensions/metadata-manager/batch');assert.equal(page.navigation,true);assert.deepEqual(registeredPages(['organizer']),[])
 assert.equal(registeredActions(['metadata-manager'],'album.meta.arranger').length,1)
})

test('batch page filters without dropping selection, reuses association, previews subset, and stops between albums',async()=>{
 const text=await src('extensions/metadata-manager/MetadataBatchPage.vue'),calls=[],opened=[],library={revision:0};let mount,dispose,vm
 const album=(id,status,counts)=>({albumId:id,title:id,artist:'Artist',root:'r',source:'mora',status,counts,missing:{album:1,track:2},links:{},tracks:1})
 const albums=[album('a',{apple:'cached',mora:'cached',qobuz:'unbound'},{album:1,track:1}),album('b',{apple:'bound',mora:'cached',qobuz:'unbound'},{album:1,track:1}),album('c',{apple:'unbound',mora:'unbound',qobuz:'unbound'},{album:0,track:0})]
 const profile={album:{copyright:['apple']},track:{arranger:['mora']}}
 const dispatch=async(id,action,params)=>{calls.push({id,action,params});assert.equal(id,'metadata-manager');if(action.endsWith('.list'))return {albums,roots:[{id:'r',name:'Library'}],profile};if(action.endsWith('.preview'))return {...albums.find(a=>a.albumId===params.albumId),fields:params.fields,signature:params.albumId+'-signed',writes:[{scope:'album',field:'copyright',value:'Rights',source:'apple'},{scope:'track',field:'arranger',trackId:'t',value:['A'],source:'mora'}],skipped:{}};if(action.endsWith('.apply')){vm.stop.value=true;return {counts:{album:0,track:1}}}throw Error('unexpected action')}
 vm=state(text,{ref,computed,watch:()=>{},onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,inject:()=>null,useExtensions:()=>({actions:m=>registeredActions(['metadata-manager'],m),open:(...a)=>opened.push(a)}),useLibrary:()=>library,dispatch},'rows,selected,tab,keyword,provider,status,filtered,chosen,hiddenCount,toggle,association,preview,fields,toggleScope,totalWrites,execute,completed,stop,scopeExpanded,toggleScopeExpanded')
 await mount();assert.deepEqual(vm.selected.value,['a','b']);assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['a','b'])
 vm.keyword.value='b';assert.equal(vm.chosen.value.length,2);assert.equal(vm.hiddenCount.value,1);vm.keyword.value='';vm.provider.value='apple';vm.status.value='cached';assert.deepEqual(vm.filtered.value.map(a=>a.albumId),['a'])
 vm.association(albums[0],'mora');assert.equal(opened[0][0].mount,'album.meta.identifiers');assert.equal(opened[0][1].initialProvider,'mora')
 await vm.preview();assert.equal(vm.totalWrites.value,4);assert.deepEqual(vm.scopeExpanded.value,{album:false,track:false})
 vm.toggleScopeExpanded('track');assert.equal(vm.scopeExpanded.value.track,true);assert.equal(vm.totalWrites.value,4)
 vm.toggleScope('album',false);assert.equal(vm.totalWrites.value,2);vm.toggleScopeExpanded('track');assert.equal(vm.scopeExpanded.value.track,false);assert.equal(vm.totalWrites.value,2)
 await vm.execute();const apply=calls.filter(c=>c.action.endsWith('.apply'));assert.equal(apply.length,1);assert.deepEqual(apply[0].params.applyFields,{album:[],track:['arranger']});assert.equal(apply[0].params.signature,'a-signed');assert.equal(vm.completed.value.stopped,true);assert.equal(vm.completed.value.track,1);assert.equal(library.revision,1);dispose()
})

test('single field defaults to first configured provider without disabling other platforms',async()=>{
 const text=await src('extensions/shared/catalog/MetadataPanel.vue');let mount,dispose;const calls=[]
 const vm=state(text,{ref,computed,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,nextTick:async()=>{},defineProps:()=>({context:{albumId:'a',field:'arranger'}}),defineEmits:()=>()=>{},dispatch:async(ext,action,params)=>{calls.push({action,params});return action==='metadata.context'?{artist:'A',album:'B',providers:['apple','mora','qobuz'],preferredProvider:'mora',links:{}}:[]}},'provider,providers,switchProvider,search')
 await mount();assert.equal(vm.provider.value,'mora');assert.deepEqual(vm.providers.value,['apple','mora','qobuz']);await vm.switchProvider('qobuz');await vm.search();assert.equal(calls.at(-1).params.provider,'qobuz');dispose()
})


test('preview groups writes by scope, disc and stable track ID without changing the selected plan',async()=>{
 const text=await src('extensions/metadata-manager/MetadataBatchPage.vue')
 const vm=state(text,{ref,computed,watch:()=>{},onMounted:()=>{},onBeforeUnmount:()=>{},inject:()=>null,useExtensions:()=>({}),useLibrary:()=>({})},'groupWrites,plans,fields,planned,totalWrites,toggleField')
 const writes=[{scope:'album',field:'record_label',value:'Label',source:'mora'},
 {scope:'track',trackId:'a',disc:1,track:1,title:'Same',field:'producer',value:['P'],source:'mora'},
 {scope:'track',trackId:'a',disc:1,track:1,title:'Same',field:'release_date',value:['2020'],source:'apple'},
 {scope:'track',trackId:'b',disc:2,track:1,title:'Same',field:'producer',value:['Q'],source:'mora'}]
 const original=JSON.stringify(writes)
 vm.plans.value=[{albumId:'a',signature:'unchanged',writes}];vm.fields.value={album:['record_label'],track:['producer','release_date']}
 const {groups}=vm.planned.value[0]
 assert.equal(groups.album.length,1);assert.equal(groups.trackCount,2);assert.equal(groups.writeCount,3)
 assert.deepEqual(groups.discs.map(d=>[d.disc,d.count,d.tracks.map(t=>t.id)]),[[1,2,['a']],[2,1,['b']]])
 assert.equal(groups.discs[0].tracks[0].writes.length,2)
 vm.toggleField('track','producer',false);assert.equal(vm.totalWrites.value,2);assert.equal(vm.planned.value[0].groups.trackCount,1)
 assert.equal(vm.planned.value[0].signature,'unchanged');assert.equal(JSON.stringify(writes),original)
 assert.match(text,/v-for="d in p.groups.discs"/);assert.match(text,/v-for="t in d.tracks"/)
 for(const key of ['producer','track_release_date'])assert.equal(registeredActions(['metadata-manager'],'album.meta.'+key).length,1)
})

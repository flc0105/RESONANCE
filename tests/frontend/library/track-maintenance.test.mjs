import test from 'node:test'
import assert from 'node:assert/strict'
import {src,script,instantiate,ref,computed} from '../fixtures/ui-action-fixture.mjs'

test('track merge automatically selects a unique exact-position candidate before confirmation',async()=>{
 const text=await src('features/library/components/TrackMergeDialog.vue'),table=await src('features/library/components/TrackTable.vue'),settings=await src('features/settings/SettingsView.vue')
 assert.match(table,/v-if="getWorkspace\(\).online&&menu.t.available===0" @click="openMerge"/);assert.match(table,/function openAvailableVersions\(\)\{const m=menu.value,button=trigger;if\(m&&button\)openMenu/)
 assert.match(settings,/TrackMergeDialog v-if="invalidOpen&&visible\.server"/)
 const calls=[],a={id:'old',album:'A',disc:1,track:1,offset_ms:12,saved_track_meta:{meta:{},sources:{}}},b={id:'new',album:'A',disc:1,track:1,offset_ms:24,saved_track_meta:{meta:{},sources:{}}};let closed=false
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({sourceId:'old'}),defineEmits:()=>()=>closed=true,useLibrary:()=>({refresh:async()=>calls.push('refresh'),notify:()=>{},fail:()=>{}}),query:p=>new URLSearchParams(p).toString(),api:async(path,method,data)=>{calls.push([path,method,data]);if(method==='POST')return b;if(path.endsWith('/related'))return [{id:'other'},b];return {source:a,target:path.includes('target=')?b:null,signature:'merge-token'}}},'{openSource,select,merge,rows,target,choice,conflict,error}')
 await state.openSource('old');assert.equal(state.rows.value[0].id,'new');assert.equal(state.target.value.id,'new');assert.equal(state.conflict.value,true);await state.merge();assert.ok(!calls.some(c=>c[1]==='POST'))
 state.choice.value='target';await state.merge();assert.deepEqual(calls.find(c=>c[1]==='POST')[2],{target:'new',offsets:[12,24],offset_choice:'target',metadata_preview:[a.saved_track_meta,b.saved_track_meta],metadata_choice:null,signature:'merge-token',album_choice:null,album_metadata_choice:null,album_identifier_choices:{}});assert.equal(closed,true)
})


test('unavailable management keeps page selection, filters and explicit confirmed removal',async()=>{
 const dialog=await src('features/library/components/TrackMergeDialog.vue'),table=await src('features/library/components/TrackTable.vue'),remove=await src('features/library/components/TrackRemoveDialog.vue')
 assert.match(table,/v-if="getWorkspace\(\).online&&menu.t.available===0" @click="openRemove"/)
 assert.match(dialog,/TrackRemoveDialog v-if="removal"/)
 const calls=[],rows=[{id:'a'},{id:'b'}], counts={all:3,personal:1,empty:2}
 const state=instantiate(dialog,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({}),defineEmits:()=>()=>{},useLibrary:()=>({}),query:p=>new URLSearchParams(p).toString(),api:async(path)=>{calls.push(path);return {items:path.includes('offset=100')?[{id:'c'}]:rows,total:101,counts}}},'{list,toggle,togglePage,setPersonal,selected,openRemoval,removal,personalFilter,removed,page}')
 await state.list();state.togglePage(true);assert.deepEqual(state.selected.value,['a','b']);await state.list(1);state.toggle('c',true);assert.deepEqual(state.selected.value,['a','b','c']);state.openRemoval(state.selected.value.slice());assert.deepEqual(state.removal.value.ids,['a','b','c']);await state.removed(['c']);assert.deepEqual(state.selected.value,['a','b']);assert.equal(state.page.value,1);await state.setPersonal('empty');assert.deepEqual(state.selected.value,[]);assert.ok(calls.at(-1).includes('personal=empty'));state.openRemoval(null);assert.equal(state.removal.value.ids,null)
 const req=[],emits=[],plan={ids:['a'],personal:1,signature:'remove-token',safe_only:true,protected:2,offline:0,uncertain:0}
 const confirm=instantiate(remove,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({ids:null}),defineEmits:()=> (...a)=>emits.push(a),useLibrary:()=>({refresh:async()=>{},notify:()=>{},fail:()=>{}}),api:async(path,method,data)=>{req.push([path,method,data]);return path.endsWith('/preview')?plan:{removed:1}}},'{preview,remove,plan,error}')
 await confirm.remove();assert.equal(req.length,0);await confirm.preview();assert.equal(req.length,1);assert.deepEqual(req[0][2],{ids:null});await confirm.remove();assert.deepEqual(req[1][2],{ids:['a'],safe_only:true,personal:1,signature:'remove-token'});assert.deepEqual(emits,[['removed',['a']],['close']])
})



test('a unique same-file alias is automatically selected but still requires confirmation',async()=>{
 const text=await src('features/library/components/TrackMergeDialog.vue'),calls=[]
 const a={id:'old',album:'A',disc:1,track:1},b={id:'new',album:'B',disc:1,track:1}
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({sourceId:'old'}),defineEmits:()=>()=>{},useLibrary:()=>({}),useExtensions:()=>null,api:async(path,method)=>{calls.push([path,method]);return path.includes('target=')?{source:a,target:b,signature:'same-file-plan'}:{source:a,target:null,same_file_targets:[b]}}},'{openSource,rows,target}')
 await state.openSource('old');assert.deepEqual(state.rows.value,[b]);assert.equal(state.target.value.id,'new');assert.equal(calls.length,2)
})


test('track suggestions from another album are shown without unsafe auto-selection',async()=>{
 const text=await src('features/library/components/TrackMergeDialog.vue')
 const source={id:'old',album:'Original',albumartist:'Artist',disc:1,track:1},candidate={id:'compilation-track',album:'Compilation',albumartist:'Artist',disc:1,track:1}
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({sourceId:'old'}),defineEmits:()=>()=>{},useLibrary:()=>({}),api:async(path)=>path.endsWith('/related')?[candidate]:{source,target:null}},'{openSource,rows,target}')
 await state.openSource('old');assert.deepEqual(state.rows.value,[candidate]);assert.equal(state.target.value,null)
})

test('maintenance tabs default to albums, preserve track selection and refresh the active panel',async()=>{
 const text=await src('features/library/components/TrackMergeDialog.vue'),calls=[]
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({}),defineEmits:()=>()=>{},useLibrary:()=>({}),query:p=>new URLSearchParams(p).toString(),api:async path=>{calls.push(path);return {items:[{id:'a'}],total:1,counts:{all:1,personal:0,empty:1}}}},'{setTab,tab,visited,list,toggle,selected,albumPanel,peoplePanel,cachePanel,subBusy,refreshTab}')
 assert.equal(state.tab.value,'album');assert.deepEqual(state.visited.value,['album']);await state.list();state.toggle('a',true);state.setTab('track');await state.list();assert.equal(state.tab.value,'track');assert.deepEqual(state.selected.value,['a']);assert.deepEqual(state.visited.value,['album','track'])
 state.albumPanel.value={busy:false,loading:false,refresh:()=>calls.push('album')};state.setTab('album');assert.equal(calls.at(-1),'album');state.setTab('person');assert.equal(state.tab.value,'person');state.peoplePanel.value={busy:true,refresh:()=>calls.push('people')};state.setTab('cache');assert.equal(state.tab.value,'person');state.peoplePanel.value.busy=false;state.setTab('cache');state.cachePanel.value={busy:false,refresh:()=>calls.push('cache')};state.refreshTab();assert.equal(calls.at(-1),'cache');state.setTab('person');assert.equal(calls.at(-1),'people');assert.deepEqual(state.selected.value,['a'])
 const detail=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({sourceId:'track-id'}),defineEmits:()=>()=>{},useLibrary:()=>({}),query:p=>new URLSearchParams(p).toString(),api:async()=>({})},'{tab,visited}');assert.equal(detail.tab.value,'track');assert.deepEqual(detail.visited.value,['track'])
})

test('album maintenance auto-discovers a target, previews track mappings, and uses shared selectors',async()=>{
 const text=await src('features/library/components/AlbumMaintenance.vue'),requests=[],notices=[],refreshes=[]
 assert.doesNotMatch(text,/<select\b/i);assert.doesNotMatch(text,/孤儿资料|orphan/i);assert.match(text,/UiSelect/)
 const row={id:'old',album:'Same album',artist:'Artist',source:'Unknown',total_tracks:2,unavailable_tracks:2,available_tracks:0,metadata_count:0,identifier_count:0,favorite:false,hidden:false}
 const candidate={id:'new',album:'Same album',albumartist:'Artist',source:'Qobuz',cover:'cover',tracks:2,matched_tracks:2,positioned_matches:2}
 const plan={kind:'tracks',source:{id:'old',album:'Same album',artist:'Artist',source:'Unknown',meta:{},identifiers:{}},target:{id:'new',album:'Same album',artist:'Artist',source:'Qobuz',meta:{},identifiers:{}},source_tracks:[{id:'old-track',title:'Song',artist:'Artist',disc:1,track:1,target_id:'new-track',metadata_conflicts:[],offset_conflict:false}],target_tracks:[{id:'new-track',title:'Song',artist:'Artist',disc:1,track:1}],pairs:[{source:{id:'old-track'},target:{id:'new-track'},metadata_conflicts:[],offset_conflict:false,blocked_reason:null,hidden_conflict:false}],unmatched:[],matched:1,blocked:0,remaining:0,album_plan:null,album_has_data:false,can_transfer:true,signature:'plan'}
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineExpose:()=>{},albumFields:[],trackFields:[],formatTrackValue:v=>String(v),useLibrary:()=>({refresh:async()=>refreshes.push('refresh'),notify:v=>notices.push(v),fail:()=>{}}),query:p=>new URLSearchParams(p).toString(),api:async(path,method,data)=>{requests.push([path,method,data]);if(path.endsWith('/targets'))return {items:[candidate],suggested_target_id:'new'};if(path.endsWith('/preview'))return plan;if(path.endsWith('/transfer'))return {moved_tracks:1,remaining_tracks:0,album_data_transferred:false};return {items:[row],counts:{all:1},total:1}}},'{load,open,chooseTarget,setMapping,transfer,selected,targetId,targetCandidates,plan,canTransfer,manualTargets,rows}')
 await state.load();assert.equal(state.rows.value[0].id,'old');await state.open(row);assert.equal(state.targetId.value,'new');assert.deepEqual(state.targetCandidates.value,[candidate]);assert.equal(state.plan.value,plan);assert.equal(state.canTransfer.value,true)
 await state.setMapping('old-track','new-track');assert.deepEqual(state.manualTargets.value,{'old-track':'new-track'});await state.transfer()
 const payload=requests.find(r=>r[0].endsWith('/transfer'))[2];assert.deepEqual(payload.mappings,[{source_id:'old-track',target_id:'new-track'}]);assert.deepEqual(payload.choices,{'old-track':{}});assert.equal(payload.signature,'plan');assert.equal(state.selected.value,null);assert.equal(notices[0],'已迁移 1 首曲目');assert.deepEqual(refreshes,['refresh'])
})

test('person cleanup requires a preview and keeps protected people out of page selection',async()=>{
 const text=await src('features/library/components/PeopleMaintenance.vue'),requests=[],notices=[]
 const plan={ids:[1],items:[{id:1,name:'Unused'}],signature:'preview'}
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineExpose:()=>{},useLibrary:()=>({refresh:async()=>{},notify:v=>notices.push(v),fail:()=>{}}),query:p=>new URLSearchParams(p).toString(),api:async(path,method,data)=>{requests.push([path,method,data]);if(path.endsWith('/preview'))return plan;if(path.endsWith('/remove'))return {removed:1};return {items:[{id:1,name:'Unused'},{id:2,name:'Alias',protected_reason:'alias'}],counts:{all:2,clean:1,personal:0,protected:1},total:2}}},'{load,togglePage,selected,preview,remove,plan,canClean}')
 await state.load();state.togglePage(true);assert.deepEqual(state.selected.value,[1]);await state.remove();assert.equal(requests.length,1);await state.preview([1]);assert.deepEqual(requests.at(-1)[2],{ids:[1]});await state.remove();assert.deepEqual(requests.find(r=>r[0].endsWith('/remove'))[2],{ids:[1],signature:'preview'});assert.equal(state.plan.value,null);assert.deepEqual(state.selected.value,[]);assert.equal(notices.length,1)
})

test('media cleanup posts only chosen cache categories directly and adopts actual remaining totals',async()=>{
 const text=await src('features/library/components/MediaCacheMaintenance.vue'),requests=[],notices=[]
 const initial={artwork:{count:2,bytes:20},cover:{count:1,bytes:10},waveform:{count:0,bytes:0}},remaining={...initial,cover:{count:0,bytes:0}}
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineExpose:()=>{},Image:{},Disc3:{},AudioWaveform:{},byteSize:n=>String(n),useLibrary:()=>({notify:v=>notices.push(v)}),api:async(path,method,data)=>{requests.push([path,method,data]);return method==='POST'?{removed:{cover:initial.cover},errors:[],remaining}:initial}},'{refresh,clean,toggle,total,stats,canCleanSelected}')
 await state.refresh();state.toggle('artwork',false);assert.equal(state.total.value,10);await state.clean();assert.deepEqual(requests.at(-1)[2],{categories:['cover']});assert.deepEqual(state.stats.value,remaining);assert.equal(state.canCleanSelected.value,false);assert.equal(notices.length,1)
})


test('global cleanup can confirm orphan album data even with no unavailable tracks',async()=>{
 const text=await src('features/library/components/TrackRemoveDialog.vue'),requests=[],notices=[],emits=[]
 const plan={ids:[],personal:0,orphan_albums:[{id:'orphan',meta:{description:'saved'}}],safe_only:true,signature:'album-preview'}
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({ids:null}),defineEmits:()=> (...args)=>emits.push(args),useLibrary:()=>({refresh:async()=>{},notify:v=>notices.push(v),fail:()=>{}}),api:async(path,method,data)=>{requests.push([path,method,data]);return path.endsWith('/preview')?plan:{removed:0,albums_removed:1}}},'{preview,remove,canRemove}')
 await state.preview();assert.equal(state.canRemove.value,true);await state.remove();assert.deepEqual(requests.at(-1)[2],{ids:[],safe_only:true,personal:0,signature:'album-preview'});assert.equal(notices.length,1);assert.deepEqual(emits,[['removed',[]],['close']])
})

test('person preview limits the initial list, shows personal records first, and preserves the full removal plan',async()=>{
 const text=await src('features/library/components/PeopleMaintenance.vue'),requests=[]
 const items=Array.from({length:112},(_,i)=>({id:i+1,name:'Person '+i,personal:i===111})),plan={ids:items.map(r=>r.id),items,signature:'preview'}
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineExpose:()=>{},useLibrary:()=>({refresh:async()=>{},notify:()=>{},fail:()=>{}}),query:p=>new URLSearchParams(p).toString(),api:async(path,method,data)=>{requests.push([path,method,data]);if(path.endsWith('/preview'))return plan;if(path.endsWith('/remove'))return {removed:112};return {items:[],total:0,counts:{all:0,clean:0,personal:0,protected:0}}}},'{preview,remove,showAllPeople,visiblePeople,remainingPeople}')
 await state.preview(plan.ids);assert.equal(state.visiblePeople.value.length,5);assert.equal(state.remainingPeople.value,107);assert.equal(state.visiblePeople.value[0].id,112);state.showAllPeople.value=true;assert.equal(state.visiblePeople.value.length,112);await state.remove();assert.deepEqual(requests.find(r=>r[0].endsWith('/remove'))[2].ids,plan.ids);await state.preview(plan.ids);assert.equal(state.showAllPeople.value,false)
})

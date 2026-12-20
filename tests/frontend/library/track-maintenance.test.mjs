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
 state.choice.value='target';await state.merge();assert.deepEqual(calls.find(c=>c[1]==='POST')[2],{target:'new',offsets:[12,24],offset_choice:'target',metadata_preview:[a.saved_track_meta,b.saved_track_meta],metadata_choice:null,signature:'merge-token',album_choice:null,album_metadata_choice:null});assert.equal(closed,true)
})


test('track cleanup is owned by the album hierarchy and keeps the shared removal confirmation',async()=>{
 const dialog=await src('features/library/components/TrackMergeDialog.vue'),album=await src('features/library/components/AlbumMaintenance.vue'),table=await src('features/library/components/TrackTable.vue'),remove=await src('features/library/components/TrackRemoveDialog.vue')
 assert.match(table,/v-if="getWorkspace\(\).online&&menu.t.available===0" @click="openRemove"/)
 assert.match(dialog,/@merge-track="openSource"/);assert.doesNotMatch(dialog,/TrackRemoveDialog|tab==='track'/)
 assert.doesNotMatch(dialog+album,/identifier|商品关联|provider/i)
 assert.match(album,/TrackRemoveDialog v-if="removal"/);assert.match(album,/移除所选/);assert.match(album,/一键清除/)
 const req=[],emits=[],plan={ids:['a'],personal:1,signature:'remove-token',safe_only:true,protected:2,offline:0,uncertain:0}
 const confirm=instantiate(remove,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({ids:null}),defineEmits:()=> (...a)=>emits.push(a),useLibrary:()=>({refresh:async()=>{},notify:()=>{},fail:()=>{}}),api:async(path,method,data)=>{req.push([path,method,data]);return path.endsWith('/preview')?plan:{removed:1}}},'{preview,remove,plan,error}')
 await confirm.preview();await confirm.remove();assert.deepEqual(req[1][2],{ids:['a'],safe_only:true,personal:1,signature:'remove-token'});assert.deepEqual(emits,[['removed',['a']],['close']])
})


test('a unique same-file alias is automatically selected but still requires confirmation',async()=>{
 const text=await src('features/library/components/TrackMergeDialog.vue'),calls=[]
 const a={id:'old',album:'A',disc:1,track:1},b={id:'new',album:'B',disc:1,track:1}
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({sourceId:'old'}),defineEmits:()=>()=>{},useLibrary:()=>({}),useExtensions:()=>null,query:p=>new URLSearchParams(p).toString(),api:async(path,method)=>{calls.push([path,method]);return path.includes('target=')?{source:a,target:b,signature:'same-file-plan'}:{source:a,target:null,same_file_targets:[b]}}},'{openSource,rows,target}')
 await state.openSource('old');assert.deepEqual(state.rows.value,[b]);assert.equal(state.target.value.id,'new');assert.equal(calls.length,2)
})


test('track suggestions from another album are shown without unsafe auto-selection',async()=>{
 const text=await src('features/library/components/TrackMergeDialog.vue')
 const source={id:'old',album:'Original',albumartist:'Artist',disc:1,track:1},candidate={id:'compilation-track',album:'Compilation',albumartist:'Artist',disc:1,track:1}
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({sourceId:'old'}),defineEmits:()=>()=>{},useLibrary:()=>({}),api:async(path)=>path.endsWith('/related')?[candidate]:{source,target:null}},'{openSource,rows,target}')
 await state.openSource('old');assert.deepEqual(state.rows.value,[candidate]);assert.equal(state.target.value,null)
})

test('maintenance tabs contain one album-and-track parent and retain the parent while opening track detail',async()=>{
 const text=await src('features/library/components/TrackMergeDialog.vue')
 assert.match(text,/\{id:'album',label:'专辑与曲目'\}/);assert.doesNotMatch(text,/\{id:'track',label:'曲目'\}/)
 assert.match(text,/v-if="!sourceId"/);assert.match(text,/v-show="tab==='album'&&!source"/)
 const calls=[]
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({}),defineEmits:()=>()=>{},useLibrary:()=>({}),query:p=>new URLSearchParams(p).toString(),api:async()=>({})},'{setTab,tab,visited,albumPanel,peoplePanel,cachePanel,subBusy,refreshTab,backToMaintenance}')
 assert.equal(state.tab.value,'album');assert.deepEqual(state.visited.value,['album'])
 state.albumPanel.value={busy:false,loading:false,hasDialog:false,refresh:()=>calls.push('album')}
 state.setTab('person');assert.equal(state.tab.value,'person');state.peoplePanel.value={busy:true,refresh:()=>calls.push('people')};state.setTab('cache');assert.equal(state.tab.value,'person');state.peoplePanel.value.busy=false;state.setTab('cache');state.cachePanel.value={busy:false,refresh:()=>calls.push('cache')};state.refreshTab();assert.equal(calls.at(-1),'cache');state.setTab('album');assert.equal(calls.at(-1),'album')
 const detail=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({sourceId:'track-id'}),defineEmits:()=>()=>{},useLibrary:()=>({}),query:p=>new URLSearchParams(p).toString(),api:async()=>({})},'{tab,visited}')
 assert.equal(detail.tab.value,'album');assert.deepEqual(detail.visited.value,['album'])
})

test('single-track merge returns to the mounted album parent and refreshes its selection state',async()=>{
 const text=await src('features/library/components/TrackMergeDialog.vue'),calls=[]
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineProps:()=>({}),defineEmits:()=>()=>{},useLibrary:()=>({refresh:async()=>calls.push('library-refresh'),notify:v=>calls.push(v),fail:()=>{}}),api:async(path,method,data)=>{calls.push([path,method,data]);return {}}},'{merge,source,target,albumPanel,backToMaintenance,loading,busy}')
 state.source.value={id:'old-track',offset_ms:null,saved_track_meta:{meta:{},sources:{}}};state.target.value={id:'new-track',offset_ms:null,saved_track_meta:{meta:{},sources:{}}};state.albumPanel.value={trackMerged:id=>calls.push(['trackMerged',id]),refresh:()=>calls.push('album-refresh')}
 await state.merge();assert.equal(state.source.value,null);assert.ok(calls.some(call=>Array.isArray(call)&&call[0]==='trackMerged'&&call[1]==='old-track'));assert.equal(calls.at(-1),'album-refresh')
})

test('album maintenance auto-discovers a target, previews track mappings, and uses shared selectors',async()=>{
 const text=await src('features/library/components/AlbumMaintenance.vue'),requests=[],notices=[],refreshes=[]
 assert.doesNotMatch(text,/<select\b/i);assert.doesNotMatch(text,/孤儿资料|orphan/i);assert.match(text,/UiSelect/)
 const row={id:'old',album:'Same album',artist:'Artist',source:'Unknown',total_tracks:2,unavailable_tracks:2,available_tracks:0,metadata_count:0,favorite:false,hidden:false}
 const candidate={id:'new',album:'Same album',albumartist:'Artist',source:'Qobuz',cover:'cover',tracks:2,matched_tracks:2,positioned_matches:2}
 const plan={kind:'tracks',source:{id:'old',album:'Same album',artist:'Artist',source:'Unknown',meta:{}},target:{id:'new',album:'Same album',artist:'Artist',source:'Qobuz',meta:{}},source_tracks:[{id:'old-track',title:'Song',artist:'Artist',disc:1,track:1,target_id:'new-track',metadata_conflicts:[],offset_conflict:false}],target_tracks:[{id:'new-track',title:'Song',artist:'Artist',disc:1,track:1}],pairs:[{source:{id:'old-track'},target:{id:'new-track'},metadata_conflicts:[],offset_conflict:false,blocked_reason:null,hidden_conflict:false}],unmatched:[],matched:1,blocked:0,remaining:0,album_plan:null,album_has_data:false,can_transfer:true,signature:'plan'}
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineExpose:()=>{},defineEmits:()=>()=>{},albumFields:[],trackFields:[],formatTrackValue:v=>String(v),useLibrary:()=>({refresh:async()=>refreshes.push('refresh'),notify:v=>notices.push(v),fail:()=>{}}),query:p=>new URLSearchParams(p).toString(),api:async(path,method,data)=>{requests.push([path,method,data]);if(path.endsWith('/targets'))return {items:[candidate],suggested_target_id:'new'};if(path.endsWith('/preview'))return plan;if(path.endsWith('/transfer'))return {moved_tracks:1,remaining_tracks:0,album_data_transferred:false};return {items:[row],counts:{all:1},track_counts:{all:2,personal:1,empty:1},unassigned:{total:0,counts:{all:0,personal:0,empty:0}},total:1}}},'{load,open,chooseTarget,setMapping,transfer,selected,targetId,targetCandidates,plan,canTransfer,manualTargets,rows,selectedTrackIds}')
 await state.load();assert.equal(state.rows.value[0].id,'old');await state.open(row);assert.equal(state.targetId.value,'new');assert.deepEqual(state.targetCandidates.value,[candidate]);assert.equal(state.plan.value,plan);assert.equal(state.canTransfer.value,true)
 await state.setMapping('old-track','new-track');assert.deepEqual(state.manualTargets.value,{'old-track':'new-track'});state.selectedTrackIds.value=['old-track','other-track'];await state.transfer()
 const payload=requests.find(r=>r[0].endsWith('/transfer'))[2];assert.deepEqual(payload.mappings,[{source_id:'old-track',target_id:'new-track'}]);assert.deepEqual(payload.choices,{'old-track':{}});assert.equal(payload.signature,'plan');assert.equal(state.selected.value,null);assert.deepEqual(state.selectedTrackIds.value,['other-track']);assert.equal(notices[0],'已迁移 1 首曲目');assert.deepEqual(refreshes,['refresh'])
})

test('album maintenance lazily expands filtered tracks, includes unassigned tracks, and selects a whole group',async()=>{
 const text=await src('features/library/components/AlbumMaintenance.vue'),requests=[]
 const album={id:'album-a',album:'Album A',artist:'Artist',source:'mora',unavailable_tracks:2,available_tracks:1,total_tracks:3,filtered_unavailable_tracks:1}
 const track={id:'dead-a',title:'Needle Song',artist:'Artist',album:'Album A',unavailable_reason:'missing',has_personal_data:true}
 const unassigned={id:'dead-u',title:'Unassigned Song',artist:'Artist',unavailable_reason:'missing',has_personal_data:false}
 const state=instantiate(text,{ref,computed,onMounted:()=>{},onBeforeUnmount:()=>{},defineExpose:()=>{},defineEmits:()=>()=>{},albumFields:[],trackFields:[],formatTrackValue:v=>String(v),useLibrary:()=>({}),query:p=>new URLSearchParams(p).toString(),api:async(path,method,data)=>{
   requests.push([path,method,data])
   if(path.includes('/unassigned-tracks?'))return {items:[unassigned],total:1,counts:{all:1,personal:0,empty:1}}
   if(path.includes('/tracks?'))return {items:[track],total:1,counts:{all:1,personal:1,empty:0}}
   return {items:[album],total:1,counts:{all:1},track_counts:{all:2,personal:1,empty:1},unassigned:{total:1,counts:{all:1,personal:0,empty:1}}}
 }},'{load,rows,unassigned,toggleExpanded,groupItems,groupTotal,toggleGroupSelection,selectedTrackIds,groupAllSelected,setPersonal,personalFilter,search,searchList,expanded}')
 await state.load();assert.equal(state.rows.value[0].id,'album-a');assert.equal(state.unassigned.value.total,1)
 await state.toggleExpanded(album);assert.equal(state.groupItems('album-a')[0].id,'dead-a');assert.ok(requests.at(-1)[0].includes('/albums/album-a/tracks'))
 await state.toggleGroupSelection(album,true);assert.deepEqual(state.selectedTrackIds.value,['dead-a']);assert.equal(state.groupAllSelected.value['album-a'],true)
 await state.toggleExpanded({id:null});assert.equal(state.groupItems('__unassigned__')[0].id,'dead-u');assert.ok(requests.at(-1)[0].includes('/unassigned-tracks?'));await state.toggleGroupSelection({id:null},true);assert.ok(state.selectedTrackIds.value.includes('dead-u'))
 await state.setPersonal('personal');assert.equal(state.personalFilter.value,'personal');assert.deepEqual(state.selectedTrackIds.value,[]);assert.equal(state.expanded.value.length,0);assert.ok(requests.at(-1)[0].includes('personal=personal'))
 assert.match(text,/emit\('merge-track',t.id\)/);assert.match(text,/未归属专辑/)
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

test('track merge comparison shows counted plays together with cumulative listening time',async()=>{
 const text=await src('features/library/components/TrackMergeDialog.vue')
 const code=script(text),start=code.indexOf('const metadataLabels'),end=code.indexOf('const mergePlan',start)
 assert.ok(start>=0&&end>start)
 const getRows=new Function('quality','time','formatTrackValue','trackFields','albumFields',
  code.slice(start,end)+'\nreturn trackCompareRows')
 const rows=getRows(()=> 'FLAC',()=> '4:03',v=>String(v),[],[])
 const counted=rows({plays:1,listened_seconds:222}).find(row=>row.key==='plays')
 const historyOnly=rows({plays:0,listened_seconds:20}).find(row=>row.key==='plays')
 const long=rows({plays:2,listened_seconds:3602}).find(row=>row.key==='plays')
 assert.equal(counted.value,'1 次（累计听歌 03:42）')
 assert.equal(historyOnly.value,'0 次（累计听歌 00:20）')
 assert.equal(long.value,'2 次（累计听歌 01:00:02）')
})

import {readFeatureSource,featureScript} from '../fixtures/feature-page-fixture.mjs'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {createFolderLoader,createFolderSearch,folderSearchScope,folderSearchScopes} from '../../../frontend/src/features/folders/folder-data.js'
import {query} from '../../../frontend/src/core/http/api.js'
const viewText=await readFeatureSource('features/folders/FoldersView.vue')
const nodeText=await readFile(new URL('../../../frontend/src/features/folders/components/FolderNode.vue',import.meta.url),'utf8')
const script=featureScript
const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
const settle=()=>new Promise(resolve=>setImmediate(resolve))
function fixture(initial={library_id:'a',path:'Japan'},fetchSearch=async()=>[],storage=new Map()){
 const route={path:'/folders',query:initial},history=[initial],calls=[],searches=[],browse=[],errors=[],watchers=[],libraries=['a','b','c','d'].map(id=>({id,name:id.toUpperCase(),online:id!=='b'}))
 const library={stats:{libraries},revision:1,scan:{running:false},start:(...a)=>calls.push(['scan',...a]),choose:a=>calls.push(['choose',a]),notify:()=>{},fail:e=>errors.push(e)}
 const p={playTrack:(...a)=>calls.push(['track',...a]),playList:(...a)=>calls.push(['play',...a]),add:(...a)=>calls.push(['add',...a])}
 const directory={rel:'Same/Album',name:'Album',directory:true},track=id=>({rel:'Same/song.flac',name:'song.flac',track:{id,library_id:id.slice(0,1)}})
 const loader=createFolderLoader(async(id,path)=>{browse.push([id,path]);return [directory]})
 const searcher=createFolderSearch((id,path,q,signal)=>{searches.push([id,path,q]);return fetchSearch(id,path,q,signal)})
 function syncWatchers(){for(const w of watchers){const after=w.read();if(JSON.stringify(after)!==JSON.stringify(w.last)){w.last=after;w.fn(after)}}}
 function navigate(q,replace){route.query=q;if(replace)history[history.length-1]=q;else history.push(q);syncWatchers()}
 library.refresh=async()=>{library.revision++;syncWatchers()}
 const deps={ref,computed,watch:(source,fn,opts)=>{const read=()=>Array.isArray(source)?source.map(s=>typeof s==='function'?s():s.value):typeof source==='function'?source():source.value;const last=read();watchers.push({read,last,fn});if(opts?.immediate)fn(last)},provide:()=>{},onMounted:()=>{},onUnmounted:()=>{},nextTick:async()=>{},useRoute:()=>route,useRouter:()=>({replace:v=>navigate(v.query,true),push:v=>navigate(v.query,false)}),useLibrary:()=>library,usePlayer:()=>p,getWorkspace:()=>({}),useExtensions:()=>({actions:()=>[],open:(...a)=>calls.push(['extension',...a])}),createFolderLoader:()=>loader,createFolderSearch:()=>searcher,folderSearchScope,folderSearchScopes,localStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v)},api:async path=>{calls.push(['api',path]);return {items:[{id:'directory-track'}],total:1}},query}
 const state=new Function(...Object.keys(deps),script(viewText)+'\nreturn {searchInput,searchTerm,scope,allSearch,searchPath,returnSnapshot,returnToSearch,browse,fileList,groups,displayGroups,items,count,pendingCount,searchedCount,collapsed,allCollapsed,tracks,menu,load,search,setScope,exitSearch,go,toggleGroup,toggleGroups,retryGroup,click,rowMenu,action,scanFolder,extensionAction,fileOperation,openFileOperation,fileOperationDone,menuWritable} ')(...Object.values(deps))
 return {state,route,history,calls,searches,browse,storage,library,errors,directory,track,back:()=>{history.pop();navigate(history.at(-1),true)}}
}
test('three search scopes retain the original browse anchor and remember only explicit scope choice',async()=>{
 const f=fixture(),s=f.state;await settle();assert.equal(s.scope.value,'all');assert.deepEqual(f.browse,[['a','Japan']])
 s.searchInput.value=' Aimer ';s.search();await settle();assert.deepEqual(f.route.query,{library_id:'a',path:'Japan',q:'Aimer',scope:'all'});assert.deepEqual(f.searches,[['a','','Aimer'],['b','','Aimer'],['c','','Aimer'],['d','','Aimer']]);assert.equal(s.displayGroups.value.length,0);assert.equal(s.searchedCount.value,4)
 s.setScope('library');await settle();assert.equal(s.allSearch.value,false);assert.deepEqual(f.searches.at(-1),['a','','Aimer']);assert.equal(f.route.query.path,'Japan')
 s.setScope('folder');await settle();assert.deepEqual(f.searches.at(-1),['a','Japan','Aimer']);assert.equal(s.scope.value,'folder');assert.equal(f.storage.get('resonance.folderSearchScope'),'folder')
 s.exitSearch();await settle();assert.deepEqual(f.route.query,{library_id:'a',path:'Japan',q:undefined,scope:undefined});assert.equal(s.searchTerm.value,'');assert.equal(s.items.value[0].rel,'Same/Album');assert.equal(s.scope.value,'folder')
 const direct=fixture({library_id:'a',path:'Japan',q:'Aimer'},async()=>[],f.storage);await settle();assert.equal(direct.searches.length,4);assert.equal(direct.state.scope.value,'all')
 const reloaded=fixture({library_id:'a'},async()=>[],f.storage);await settle();assert.equal(reloaded.state.scope.value,'folder');assert.equal(reloaded.searches.length,0)
})
test('groups stream independently, maintain configured order, collapse independently and retry only failed root',async()=>{
 const finish=new Map()
 const f=fixture({library_id:'a',path:'Japan',q:'Aimer',scope:'all'},(id)=>new Promise((resolve,reject)=>finish.set(id,{resolve,reject}))),s=f.state
 await settle();assert.deepEqual(f.searches.map(x=>x[0]),['a','b']);assert.equal(s.pendingCount.value,4)
 finish.get('b').reject(new Error('offline'));await settle();finish.get('c').resolve([f.directory,f.track('c1')]);await settle();assert.equal(s.count.value,2);assert.equal(s.groups.value[1].status,'error');assert.equal(s.groups.value[2].status,'done');assert.equal(s.pendingCount.value,2)
 s.toggleGroup('c');assert.equal(s.collapsed.value.c,true);s.toggleGroups();assert.equal(s.allCollapsed.value,true);s.toggleGroups();assert.equal(s.allCollapsed.value,false)
 finish.get('a').resolve([f.directory,f.track('a1')]);finish.get('d').resolve([]);await settle();assert.deepEqual(s.displayGroups.value.map(g=>g.library_id),['a','b','c']);assert.equal(s.count.value,4);assert.equal(s.searchedCount.value,3)
 const retry=s.retryGroup('b');await settle();assert.deepEqual(f.searches.map(x=>x[0]),['a','b','c','d','b']);finish.get('b').resolve([f.directory]);await retry;assert.equal(s.count.value,5);assert.equal(s.searchedCount.value,4);assert.deepEqual(s.displayGroups.value.map(g=>g.library_id),['a','b','c']);assert.deepEqual(s.tracks.value.map(t=>t.id),['a1','c1'])
})
test('same relative paths in different libraries navigate and execute folder actions on the clicked root; back restores search',async()=>{
 const f=fixture({library_id:'a',path:'Japan',q:'Aimer',scope:'all'},async id=>[{name:'Album',rel:'Same/Album',directory:true},{name:'song',rel:'Same/song',track:{id:id+'1'}}]),s=f.state;await settle()
 const event={type:'contextmenu',clientX:0,clientY:0,currentTarget:{getBoundingClientRect:()=>({})}}
 s.rowMenu(event,f.directory,'c');assert.equal(s.menu.value.library_id,'c');await s.scanFolder();assert.deepEqual(f.calls.at(-1),['scan',false,{library_id:'c',folder:'Same/Album'}])
 s.rowMenu(event,f.directory,'b');await s.action('next');assert.match(f.calls.find(x=>x[0]==='api')[1],/library_id=b&folder=Same%2FAlbum/);assert.deepEqual(f.calls.at(-1),['add',[{id:'directory-track'}],true]);s.rowMenu(event,f.directory,'d');s.extensionAction({key:'organizer'});assert.deepEqual(f.calls.at(-1),['extension',{key:'organizer'},{library_id:'d',path:'Same/Album',name:'Album'}])
 s.click(s.groups.value[2].rows[1],'c');assert.equal(f.calls.at(-1)[0],'track');assert.equal(f.calls.at(-1)[2],2);assert.deepEqual(f.calls.at(-1)[1].map(t=>t.id),['a1','b1','c1','d1']);assert.equal(f.route.query.q,'Aimer')
 s.click(f.directory,'d');await settle();assert.equal(f.route.query.library_id,'d');assert.equal(f.route.query.path,'Same/Album');assert.ok(f.route.query.searchBack);assert.equal(s.returnSnapshot.value.query.q,'Aimer');assert.equal(s.allSearch.value,false);f.back();await settle();assert.equal(s.allSearch.value,true);assert.equal(f.route.query.library_id,'a');assert.equal(s.count.value,8);assert.equal(f.searches.length,4);s.exitSearch();await settle();assert.equal(f.route.query.library_id,'a');assert.equal(f.route.query.path,'Japan');assert.equal(f.errors.length,0)
 assert.match(viewText,/JSON.stringify\(\[group.library_id,f.rel\]\)/);assert.match(viewText,/menu.library_id===group.library_id&&menu.path===f.rel/);assert.match(viewText,/library_id:menu.value\?\.library_id,path:menu.value\?\.path/)
})
test('all-search selection is visually hidden without changing the tree browse anchor; grouped and ungrouped rows share markup',()=>{
 const expr=nodeText.match(/const selected=computed\(([^\n]+)\)/)[1]
 const props={library:{id:'a'},path:'Japan',selectedLibrary:'a',selectedPath:'Japan',hideSelection:false};const selected=new Function('props','computed',`return computed(${expr})`)(props,computed)
 assert.equal(selected.value,true);props.hideSelection=true;assert.equal(selected.value,false);props.hideSelection=false;assert.equal(selected.value,true)
 assert.match(nodeText,/:hide-selection="hideSelection"/);assert.match(viewText,/:hide-selection="allSearch"/);assert.match(viewText,/v-if="allSearch" class="folder-group-header"/);assert.match(viewText,/position:sticky;top:0/);assert.equal((viewText.match(/v-for="f in group.rows"/g)||[]).length,1);assert.match(viewText,/!searchTerm" class="icon-btn folder-menu-trigger"/)
})

test('physical parent and search return are separate, and restore grouped rows, folds and scroll without another search',async()=>{
 const f=fixture({library_id:'a',path:'Japan',q:'Aimer',scope:'all'},async()=>[{name:'Album',rel:'Same/Album',directory:true}]),s=f.state;await settle()
 s.fileList.value={scrollTop:420};s.toggleGroup('a');s.toggleGroup('b');s.click(f.directory,'d');await settle()
 assert.equal(s.fileList.value.scrollTop,0);assert.equal(s.returnSnapshot.value.query.library_id,'a');assert.equal(s.returnSnapshot.value.scrollTop,420)
 s.browse('d','Same/Album/Disc 1');await settle();s.browse('d','Same/Album');await settle();s.browse('d','Same');await settle();assert.equal(f.route.query.path,'Same');assert.ok(s.returnSnapshot.value)
 s.browse('d','');await settle();assert.ok(s.returnSnapshot.value);assert.equal(f.route.query.path,undefined)
 s.returnToSearch();await settle();assert.equal(f.route.query.path,'Japan');assert.equal(s.scope.value,'all');assert.equal(s.searchTerm.value,'Aimer');assert.deepEqual(s.collapsed.value,{a:true,b:true});assert.equal(s.fileList.value.scrollTop,420);assert.equal(s.count.value,4);assert.equal(f.searches.length,4)
 f.back();await settle();assert.ok(s.returnSnapshot.value);s.go('c','Elsewhere');await settle();assert.equal(s.returnSnapshot.value,undefined);assert.equal(f.route.query.searchBack,undefined)
 assert.match(viewText,/class="folder-file-row parent-folder-row"[^\n]*返回上一级目录[^\n]*返回搜索结果/)
 assert.match(viewText,/searchTerm\?exitSearch\(\):browse\(currentLibrary.id,parentPath\)/)
})
test('single library and current directory search restore exact original query and list scroll',async()=>{
 for(const scope of ['library','folder']){
  const f=fixture({library_id:'a',path:'Japan',q:'Aimer',scope},async()=>[{name:'Album',rel:'Same/Album',directory:true}]),s=f.state;await settle();s.fileList.value={scrollTop:123};s.click(f.directory,'a');await settle();s.returnToSearch();await settle();assert.equal(s.fileList.value.scrollTop,123);assert.equal(s.scope.value,scope);assert.equal(s.count.value,1);assert.deepEqual(f.searches,[['a',scope==='folder'?'Japan':'','Aimer']]);s.exitSearch();await settle();assert.equal(f.route.query.path,'Japan');assert.equal(s.searchTerm.value,'')
 }
})
test('return resumes only unfinished groups and preserves failed groups for explicit retry',async()=>{
 let hold=true;const pending=new Map();const f=fixture({library_id:'a',path:'Japan',q:'Aimer',scope:'all'},(id,path,q,signal)=>{
  if(id==='a')return Promise.resolve([{name:'Album',rel:'Same/Album',directory:true}]);if(id==='b')return Promise.reject(new Error('offline'));if(!hold)return Promise.resolve([])
  return new Promise((resolve,reject)=>{pending.set(id,resolve);signal.addEventListener('abort',()=>reject(new Error('aborted')),{once:true})})
 }),s=f.state;await settle();assert.equal(s.searchedCount.value,1);assert.equal(s.pendingCount.value,2);s.click(f.directory,'a');await settle();hold=false;s.returnToSearch();await settle();assert.equal(s.searchedCount.value,3);assert.equal(s.pendingCount.value,0);assert.equal(s.groups.value[1].status,'error');assert.deepEqual(f.searches.map(x=>x[0]),['a','b','c','d','c','d']);assert.equal(s.count.value,1)
})
test('revision change invalidates cached rows while retaining folds and scroll; explicit new search is fresh',async()=>{
 let result='old';const f=fixture({library_id:'a',path:'Japan',q:'Aimer',scope:'all'},async()=>[{name:result,rel:'Same/Album',directory:true}]),s=f.state;await settle();s.toggleGroup('b');s.fileList.value={scrollTop:88};s.click(f.directory,'a');await settle();f.library.revision++;result='new';s.returnToSearch();await settle();assert.equal(f.searches.length,8);assert.equal(s.groups.value[0].rows[0].name,'new');assert.equal(s.collapsed.value.b,true);assert.equal(s.fileList.value.scrollTop,88)
 s.click(f.directory,'a');await settle();s.searchInput.value='Other';s.search();await settle();assert.equal(s.searchTerm.value,'Other');assert.equal(s.returnSnapshot.value,null);assert.equal(f.searches.length,12);assert.deepEqual(s.collapsed.value,{})
})


test('file operation uses the clicked root for unindexed files and excludes unavailable libraries and library root rename',async()=>{
 const f=fixture({library_id:'a',path:'Japan',q:'Aimer',scope:'all'},async()=>[]),s=f.state;await settle()
 const event={type:'contextmenu',clientX:0,clientY:0,currentTarget:{getBoundingClientRect:()=>({})}}
 const raw={name:'cover.jpg',rel:'Same/Album/cover.jpg',directory:false}
 s.rowMenu(event,raw,'c');assert.equal(s.menu.value.library_id,'c');assert.equal(s.menu.value.directory,false);assert.equal(s.menuWritable.value,true)
 s.openFileOperation('mkdir');assert.equal(s.fileOperation.value,null)
 s.openFileOperation('rename');assert.equal(s.fileOperation.value.selection.library_id,'c');assert.equal(s.fileOperation.value.selection.path,raw.rel);assert.equal(s.fileOperation.value.action,'rename');assert.equal(s.menu.value,null)
 s.fileOperation.value=null;s.rowMenu(event,raw,'b');assert.equal(s.menuWritable.value,false);s.openFileOperation('move');assert.equal(s.fileOperation.value,null)
 s.menu.value={library_id:'a',path:'',directory:true};s.openFileOperation('rename');assert.equal(s.fileOperation.value,null);s.openFileOperation('mkdir');assert.equal(s.fileOperation.value.action,'mkdir')
 assert.match(viewText,/menu.directory\|\|menu.track/);assert.match(viewText,/@done="fileOperationDone"/)
})
test('moving the browsed directory follows the destination while preserving the original search return',async()=>{
 const f=fixture({library_id:'a',path:'Japan',q:'Aimer',scope:'all'},async()=>[{name:'Album',rel:'Same/Album',directory:true}]),s=f.state;await settle();s.toggleGroup('b');s.fileList.value={scrollTop:67};s.click(f.directory,'c');await settle()
 s.menu.value={library_id:'c',path:'Same/Album',directory:true};s.openFileOperation('move');await s.fileOperationDone({library_id:'d',path:'Archive/Album',directory:true});await settle()
 assert.equal(f.route.query.library_id,'d');assert.equal(f.route.query.path,'Archive/Album');assert.ok(s.returnSnapshot.value);assert.equal(s.returnSnapshot.value.revision,-1)
 s.returnToSearch();await settle();assert.equal(s.searchTerm.value,'Aimer');assert.equal(s.scope.value,'all');assert.equal(s.collapsed.value.b,true);assert.equal(s.fileList.value.scrollTop,67);assert.equal(f.searches.length,8)
})
test('renaming a search anchor remaps the saved search even while browsing a different ancestor',async()=>{
 const f=fixture({library_id:'a',path:'Japan',q:'Aimer',scope:'folder'},async()=>[{name:'Album',rel:'Japan/Album',directory:true}]),s=f.state;await settle();s.click({rel:'Japan/Album',directory:true},'a');await settle();s.browse('a','');await settle()
 s.menu.value={library_id:'a',path:'Japan',directory:true};s.openFileOperation('rename');await s.fileOperationDone({library_id:'a',path:'New Japan',directory:true});await settle()
 assert.equal(s.returnSnapshot.value.query.path,'New Japan');assert.equal(f.route.query.path,undefined);s.returnToSearch();await settle();assert.equal(f.route.query.path,'New Japan');assert.equal(s.scope.value,'folder');assert.deepEqual(f.searches.at(-1),['a','New Japan','Aimer'])
})

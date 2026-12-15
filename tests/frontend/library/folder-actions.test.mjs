import test from 'node:test'
import assert from 'node:assert/strict'
import {src,script,instantiate,ref,computed} from '../fixtures/ui-action-fixture.mjs'

test('folder failure controls retry both panes through one shared request and preserve rows',async()=>{
 const {createFolderLoader,createFolderSearch,folderSearchScope}=await import('../../../frontend/src/features/folders/folder-data.js')
 const viewText=await src('features/folders/FoldersView.vue'),nodeText=await src('features/folders/components/FolderNode.vue')
 const provided=new Map(),requests=[],route={path:'/folders',query:{root:'r'}},root={id:'r',name:'Streaming',online:false},l={revision:1,stats:{roots:[root]}}
 let fail=true
 const rows=[{name:'Album',rel:'Album',directory:true}]
 const loader=createFolderLoader(async(id,path)=>{requests.push([id,path]);if(fail)throw new Error('文件或目录不可访问');return rows})
 const trackedRef=initial=>{let value=initial;const listeners=[];return {listeners,get value(){return value},set value(next){value=next;listeners.forEach(f=>f(next))}}}
 const watch=(source,fn,options)=>{if(source?.listeners)source.listeners.push(fn);if(options?.immediate)fn(Array.isArray(source)?source.map(s=>typeof s==='function'?s():s.value):typeof source==='function'?source():source.value)}
 const shared={ref:trackedRef,computed,watch,createFolderLoader:()=>loader,createFolderSearch,folderSearchScope,useLibrary:()=>l}
 const view=instantiate(viewText,{...shared,useRoute:()=>route,useRouter:()=>({}),usePlayer:()=>({}),provide:(k,v)=>provided.set(k,v),onMounted:()=>{},onUnmounted:()=>{},getWorkspace:()=>({}),useExtensions:()=>null},'{items,err,busy,load,retry,retrySignal}')
 const node=instantiate(nodeText,{...shared,defineProps:()=>({root,path:'',selectedRoot:'r',selectedPath:''}),defineEmits:()=>()=>{},inject:(k,fallback)=>provided.get(k)??fallback,onBeforeUnmount:()=>{}},'{children,error,busy,load,retry}')
 const settle=()=>new Promise(resolve=>setImmediate(resolve))
 await settle();assert.equal(requests.length,1);assert.equal(view.err.value,'文件或目录不可访问');assert.equal(node.error.value,view.err.value)
 view.retry();assert.equal(view.busy.value,true);await settle();assert.equal(requests.length,2);assert.ok(node.error.value&&view.err.value)
 fail=false;node.retry();await settle();assert.equal(requests.length,3);assert.deepEqual(view.items.value,rows);assert.deepEqual(node.children.value,rows);assert.equal(view.err.value,'');assert.equal(node.error.value,'')
 // A failed refresh with existing rows keeps both rendered lists intact.
 l.revision++;fail=true;await Promise.all([view.load(),node.load()]);assert.equal(requests.length,4);assert.deepEqual(view.items.value,rows);assert.deepEqual(node.children.value,rows);assert.ok(view.err.value&&node.error.value)
 fail=false;view.retry();await settle();assert.equal(requests.length,5);assert.equal(view.err.value,'');assert.equal(node.error.value,'')
 // A retry from a different directory must not reload the selected pane.
 view.retrySignal.value={rootId:'other',path:''};await settle();assert.equal(requests.length,5)
 assert.match(nodeText,/v-if="error&&open"[\s\S]*class="icon-btn node-retry"[\s\S]*@click.stop="retry"/);assert.doesNotMatch(nodeText,/class="plain-button node-hint"/)
 assert.match(viewText,/class="file-list"[\s\S]*class="folder-error-state"[\s\S]*root.online===false\?'音乐库离线':'加载失败'[\s\S]*{{err}}[\s\S]*@click="retry"/)
 assert.match(viewText,/v-if="!allSearch&&!busy&&!items.length&&!err" class="empty-state"[^>]*>\{\{searchTerm\?'没有匹配结果':'目录为空'\}\}/)
})



test('global scan lives beside search, directory menu and saved settings row use exact scopes',async()=>{
 const app=await src('app/shell/ShellHeader.vue'),library=await src('features/library/LibraryView.vue'),playlist=await src('features/collections/PlaylistsView.vue'),folder=await src('features/folders/FoldersView.vue'),settings=await src('features/settings/SettingsView.vue')
 assert.match(app,/<UiSearchField[^>]*\/><\/div><IconButton v-if="!offline" class="global-scan"[\s\S]*?@click="l.start\(\).catch\(l.fail\)"/)
 assert.doesNotMatch(library,/l.start\(/);assert.doesNotMatch(playlist,/l.start\(/)
 assert.match(folder,/@click="scanFolder"/)
 assert.match(settings,/<IconButton :icon="RefreshCw"[\s\S]*?@click="scanRoot\(root\)"\/><button class="btn"[^>]*@click="cfg.roots.splice/)
 const calls=[],l={scan:{running:false},stats:{roots:[{path:'/music',id:'r'}]},start:async(...a)=>calls.push(a),fail:e=>assert.fail(e.message)},menu=ref(null),busy=ref(false)
 const scanFolder=new Function('l','menu','closeMenu',folder.slice(folder.indexOf('async function scanFolder()'),folder.indexOf('function closeMenu()'))+';return scanFolder')(l,menu,()=>{menu.value=null})
 menu.value={root:'r',path:'A/B'};await scanFolder();menu.value={root:'r',path:''};await scanFolder();menu.value={root:'r',path:'a.flac',track:{id:'t'}};await scanFolder()
 const serverLocked=computed(()=>busy.value||l.scan.running)
 const scanRoot=new Function('l','busy','serverLocked',settings.slice(settings.indexOf('function savedRoot('),settings.indexOf('const lyricOptions='))+';return scanRoot')(l,busy,serverLocked)
 await scanRoot({path:'/unsaved'});await scanRoot({path:'/music'});l.scan.running=true;await scanRoot({path:'/music'})
 assert.deepEqual(calls,[[false,{root:'r',folder:'A/B'}],[false,{root:'r'}],[false,{root:'r'}]])
})



test('directory menu highlight distinguishes the originating pane from navigation selection',async()=>{
 const view=await src('features/folders/FoldersView.vue'),node=await src('features/folders/components/FolderNode.vue'),menu=ref(null),props={root:{id:'r'},path:'B',selectedRoot:'r',selectedPath:'A'}
 const code=node.slice(node.indexOf("const contextMenu=inject('folderContext'"),node.indexOf('const open=ref('))
 const {contextTarget}=new Function('inject','computed','props',code+'\nreturn {contextTarget}')(()=>menu,computed,props)
 assert.equal(Boolean(contextTarget.value),false);menu.value={origin:'tree',root:'r',path:'B'};assert.equal(contextTarget.value,true);menu.value={origin:'row',root:'r',path:'B'};assert.equal(contextTarget.value,false);menu.value={origin:'tree',root:'other',path:'B'};assert.equal(contextTarget.value,false);menu.value=null;assert.equal(Boolean(contextTarget.value),false)
 assert.match(view,/provide\('folderContext',menu\)/);assert.match(view,/function closeMenu\(\)\{menu.value=null\}/);assert.match(node,/:class="\{chosen:selected,'context-target':contextTarget\}"/);assert.match(view,/menu\?\.origin==='row'&&menu.root===group.rootId&&menu.path===f.rel/)
})


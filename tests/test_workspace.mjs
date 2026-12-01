import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile,readdir,mkdtemp,cp,rm,writeFile,stat} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,dirname,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {readOnlineLyrics,saveOnlineLyricOffset} from '../frontend/src/lyrics-resource.js'
const src=fileURLToPath(new URL('../frontend/src/',import.meta.url))
const code=async name=>(await readFile(join(src,name),'utf8')).replace(/^import .*\n/gm,'').replace(/^export /gm,'')
const instantiate=(text,args,result)=>new Function(...Object.keys(args),text+'\nreturn '+result)(...Object.values(args))
const tick=()=>new Promise(r=>setTimeout(r,0))

test('online session works on its own; local session restores downloads without API, timers or online observers',async()=>{
 const onlineText=await code('app-session.js'),localText=await code('features/offline/app-session.js')
 function setup(mode,enabled=true){
  const calls=[],mounted=[],unmounted=[],listeners=new Map(),timers=[];let eligible=true,busy=false
  const window={addEventListener:(n,fn)=>listeners.set(n,fn),removeEventListener:(n,fn)=>{if(listeners.get(n)===fn)listeners.delete(n)}}
  const record=(n,...args)=>calls.push([n,...args]),p={restoreSession:items=>record('restore',items),loadStreamingSettings:async()=>record('quality'),clearSession:()=>record('clear'),disposeMode:()=>record('dispose')}
  const l={refresh:async()=>record('refresh'),poll:async()=>record('poll'),fail:e=>record('error',e.message),notify:t=>record('notify',t)}
  const api=async(path)=>{record('api',path);return {authenticated:true,must_change_password:false}}
  const core=instantiate(onlineText,{ref:v=>({value:v}),onMounted:fn=>mounted.push(fn),onUnmounted:fn=>unmounted.push(fn),api,clearFolder:()=>record('folder'),libraryPositions:{clear:()=>record('positions')},window,setInterval:fn=>{timers.push(fn);return timers.length},clearInterval:id=>record('clearTimer',id)},'{useAppSession,createOnlineSession}')
  const args={...core,isOffline:()=>mode,eligible:()=>eligible,access:v=>{eligible=v;record('access',v)},enterOffline:async()=>record('enterOffline'),enterOnline:async()=>record('enterOnline'),localTracks:async()=>[{id:'saved'}],useDownloads:()=>({reset:()=>record('resetDownloads'),busy:()=>busy}),window}
  const feature=enabled?instantiate(localText,args,'useOfflineAppSession'):core.useAppSession
  const session=feature({p,l,storage:{},onKey:()=>{}});mounted.forEach(fn=>fn())
  return {session,calls,listeners,timers,dispose:()=>unmounted.forEach(fn=>fn()),deny:()=>{eligible=false},setBusy:v=>{busy=v}}
 }
 const base=setup(false,false);await tick();assert.equal(base.session.ready.value,true);assert.equal(base.session.auth.value,true);assert.deepEqual(base.calls.map(c=>c[0]),['api','refresh','quality','restore']);assert.equal(base.timers.length,1);assert.equal(base.session.switchMode,undefined);base.dispose();assert.equal(base.listeners.size,0)
 const online=setup(false);await tick();assert.ok(online.calls.some(c=>c[0]==='access'&&c[1]===true));online.setBusy(true);await online.session.switchMode();assert.ok(online.calls.some(c=>c[0]==='notify'));online.setBusy(false);await online.session.switchMode();assert.ok(online.calls.some(c=>c[0]==='enterOffline'));online.listeners.get('auth-expired')();assert.equal(online.session.auth.value,false);assert.ok(online.calls.some(c=>c[0]==='access'&&c[1]===false));online.dispose();assert.equal(online.listeners.size,0)
 const local=setup(true);await tick();assert.equal(local.session.ready.value,true);assert.equal(local.session.auth.value,true);assert.deepEqual(local.calls,[['restore',[{id:'saved'}]]]);assert.equal(local.timers.length,0);assert.deepEqual([...local.listeners.keys()],['storage']);local.deny();local.listeners.get('storage')();await tick();assert.equal(local.session.auth.value,false);assert.ok(local.calls.some(c=>c[0]==='enterOnline'));assert.ok(!local.calls.some(c=>c[0]==='api'));local.dispose();assert.equal(local.listeners.size,0)
})

test('workspace supplies one common set of views with independent resource sources and optional download UI',async()=>{
 const core=instantiate(await code('workspace.js'),{useAppSession:()=>{},readOnlineLyrics,saveOnlineLyricOffset},'{onlineWorkspace,configureWorkspace,getWorkspace}')
 const names=['Download','PlayCircle','MicVocal','Ellipsis','DownloadDialog','DownloadMenuItem','CacheSettings'];const icons=Object.fromEntries(names.map(n=>[n,n]))
 const localDetails=async id=>({id,local:true}),localLyrics=async id=>({id,lines:[]}),localCover=async id=>new Blob([id]);const useDownloads=()=>({});const useOfflineAppSession=()=>{}
 const feature=instantiate(await code('features/offline/workspace.js'),{...icons,...core,localDetails,localLyrics,localCover,useDownloads,useOfflineAppSession,offlinePaths:['/downloads','/now-playing','/lyrics','/queue','/info','/signal','/menu']},'createOfflineWorkspace')
 const groups=[{label:'LIBRARY',items:[['/albums','专辑']]},{label:'PLAYBACK',items:[['/now-playing','正在播放']]}]
 assert.equal(core.getWorkspace().downloads,null);assert.equal(core.getWorkspace().homePath(),'/albums');assert.equal(core.getWorkspace().details('a/b',p=>p),'/tracks/a%2Fb')
 const online=feature(false);assert.equal(online.downloads.Dialog,'DownloadDialog');assert.equal(online.downloads.MenuItem,'DownloadMenuItem');assert.equal(online.downloads.Settings,'CacheSettings');assert.equal(online.cover('hash',false),'/api/artwork/hash');assert.equal(await (await online.cover('id',true)).text(),'id');assert.deepEqual(online.navigationGroups(groups)[0].items.map(x=>x[0]),['/albums','/downloads'])
 const offline=feature(true);assert.equal(offline.online,false);assert.equal(offline.saveLyricOffset,null);assert.equal(online.saveLyricOffset,saveOnlineLyricOffset);assert.equal(offline.downloads,null);assert.deepEqual(await offline.details('a',()=>assert.fail('network')), {id:'a',local:true});assert.deepEqual(await offline.lyrics('a',()=>assert.fail('network')),{id:'a',lines:[]});assert.equal(await (await offline.cover('id')).text(),'id');assert.deepEqual(offline.navigationGroups(groups).flatMap(g=>g.items.map(x=>x[0])),['/downloads','/now-playing']);assert.equal(offline.homePath(),'/downloads');core.configureWorkspace(offline);assert.equal(core.getWorkspace(),offline);core.configureWorkspace();assert.equal(core.getWorkspace().downloads,null)
})

test('physical removal of the feature leaves no dangling frontend imports and default mounting has no download route',async()=>{
 const dir=await mkdtemp(join(tmpdir(),'resonance-detach-'))
 try{
  await cp(src,join(dir,'src'),{recursive:true});const root=join(dir,'src'),main=join(root,'main.js')
  await rm(join(root,'features/offline'),{recursive:true,force:true})
  const raw=await readFile(main,'utf8'),detached=raw.replace(/^import \{startOfflineSupport\}.*\n/m,'').replace('startOfflineSupport(mountApplication)','mountApplication()')
  assert.notEqual(raw,detached);await writeFile(main,detached)
  async function walk(path){for(const entry of await readdir(path,{withFileTypes:true})){const file=join(path,entry.name);if(entry.isDirectory())await walk(file);else if(/\.(?:js|vue|mjs)$/.test(entry.name)){
    const text=await readFile(file,'utf8');assert.doesNotMatch(text,/from ['"][^'"\n]*features\/offline|\bisOffline\(/,file)
    const imports=[...text.matchAll(/(?:\bfrom\s*|\bimport\s*(?:\(\s*)?)['"](\.[^'"\n]+)['"]/g)]
    for(const [,specifier] of imports){const target=resolve(dirname(file),specifier.split('?')[0]);const choices=[target,target+'.js',target+'.vue',join(target,'index.js')];let exists=false;for(const choice of choices){try{if((await stat(choice)).isFile()){exists=true;break}}catch{}}assert.ok(exists,`${file}: missing ${specifier}`)}
  }}}
  await walk(root)
  let options,mounted=0,guard,remember,folderRedirects=0,remembered=0
  const makeRouter=o=>{options=o;return {options:o,beforeEach:fn=>guard=fn,afterEach:fn=>remember=fn,isReady:async()=>{}}}
  const args={createApp:()=>({use(){return this},mount(){mounted++}}),createPinia:()=>({}),disposePinia:()=>{},createRouter:makeRouter,createWebHistory:()=>({kind:'history'}),App:{},LibraryView:{},FoldersView:{},PlaybackView:{},SettingsView:{},PlaylistsView:{},MenuView:{},browserStorage:()=>({}),folderRedirect:()=>{folderRedirects++;return null},rememberFolder:()=>remembered++}
  await new Function(...Object.keys(args),detached.replace(/^import .*\n/gm,'').replace(/\nmountApplication\(\)\s*$/,'\nreturn mountApplication()'))(...Object.values(args))
  assert.equal(options.history.kind,'history');assert.equal(mounted,1);assert.ok(options.routes.some(x=>x.path==='/albums'));assert.ok(!options.routes.some(x=>x.path==='/downloads'));assert.equal(options.routes[0].redirect,'/albums');assert.equal(guard({path:'/folders'}),true);remember({},null,null);assert.equal(folderRedirects,1);assert.equal(remembered,1)
 }finally{await rm(dir,{recursive:true,force:true})}
})

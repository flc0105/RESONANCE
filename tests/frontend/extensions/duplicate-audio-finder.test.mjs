import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {extensionEntries} from '../fixtures/extension-fixture.mjs'
import {loadExtensions,registeredActions,registeredPages,pageContext} from '../../../frontend/src/extensions/registry.js'
import {Mount} from '../../../frontend/src/extensions/extension-contracts.js'
import {ID,scanContext} from '../../../frontend/src/extensions/duplicate_audio_finder/index.js'
await loadExtensions(await extensionEntries())
const source=await readFile(new URL('../../../frontend/src/extensions/duplicate_audio_finder/DuplicatePage.vue',import.meta.url),'utf8')
const setup=source.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
const ref=value=>({value})
const computed=get=>({get value(){return get()}})
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject}}
const flush=()=>new Promise(resolve=>setImmediate(resolve))
const report=(state='running',id='one',kind='identity')=>({id,state,kind,items:[],counts:{identity:{groups:0},isrc:{groups:0},streaminfo:{groups:0},pcm:{groups:0}},page_size:20,result_total:0})
function fixture(query={}){
  let mounted,unmount,nextTimer=0
  const calls=[],timers=new Map(),plays=[]
  const dispatch=(id,action,params,signal)=>{const d=deferred();calls.push({...d,id,action,params,signal});return d.promise}
  const deps={ref,computed,watch:()=>{},onMounted:f=>mounted=f,onBeforeUnmount:f=>unmount=f,ID,scanContext,useRoute:()=>({query}),
    dispatch,api:async()=>({id:'song',available:1}),usePlayer:()=>({playTrack:t=>plays.push(t)}),
    setTimeout:f=>{const id=++nextTimer;timers.set(id,f);return id},clearTimeout:id=>timers.delete(id)}
  const values=new Function(...Object.keys(deps),setup+'\nreturn {start,stop,clear,verify,refresh,play,report,ready,busy,selectedScope,checks,kind,changeKind,page,keyword,goPage,error,stopping,selection}')(...Object.values(deps))
  return {...values,calls,timers,plays,mount:()=>mounted(),unmount:()=>unmount()}
}
async function ready(f,current=null){
  const init=f.mount();f.calls.at(-1).resolve({libraries:[{id:'root',name:'Music'}],pcm_available:true});await flush();f.calls.at(-1).resolve(current);await init
}

test('plugin discovered with sidebar navigation and both optional scoped menu entries',async()=>{
  const [page]=registeredPages([ID]);assert.equal(page.path,'/extensions/duplicate_audio_finder/scan');assert.equal(page.navigation,true);assert.equal((page.contextKeys||[]).length,0)
  assert.deepEqual(pageContext(page,{}),{})
  for(const [mount,context,expected] of [[Mount.ALBUM_ACTIONS,{albumId:'a',name:'Album'},{albumId:'a'}],[Mount.FOLDER_ACTIONS,{library_id:'r',path:'sub',name:'Folder'},{library_id:'r',path:'sub'}]]){
    const [action]=registeredActions([ID],mount,context);assert.equal(action.page,'scan');assert.deepEqual(pageContext(page,action.pageContext(context)),expected)
  }
  assert.deepEqual(registeredPages([]),[]);assert.deepEqual(scanContext({library_id:['x'],path:'sub'}),{})
})

test('scan defaults, scope, poll, stale response isolation and cancellation use real page setup',async()=>{
  const f=fixture({library_id:'root',path:'sub'});await ready(f)
  assert.deepEqual(f.checks.value,['identity','isrc','streaminfo']);assert.deepEqual(f.selection(),{library_id:'root',path:'sub'})
  const start=f.start();assert.equal(f.calls.at(-1).action,'scan.start');assert.deepEqual(f.calls.at(-1).params.selection,{library_id:'root',path:'sub'});assert.equal(f.calls.at(-1).params.checks.length,3)
  f.calls.at(-1).resolve(report());await start;assert.equal(f.timers.size,1)
  const old=f.refresh();const prev=f.calls.at(-1);f.changeKind('isrc');const recent=f.calls.at(-1);assert.equal(prev.signal.aborted,true)
  recent.resolve(report('running','one','isrc'));await flush();prev.resolve(report('complete'));await old
  assert.equal(f.report.value.kind,'isrc');assert.equal(f.report.value.state,'running')
  const stop=f.stop();assert.equal(f.calls.at(-1).action,'scan.cancel');f.calls.at(-1).resolve(report('cancelled','one','isrc'));await stop
  assert.equal(f.report.value.state,'cancelled');assert.equal(f.timers.size,0)
  const clear=f.clear();assert.equal(f.calls.at(-1).action,'scan.clear');f.calls.at(-1).resolve(null);await clear;assert.equal(f.report.value,null)
  f.unmount()
})

test('late scan start after leaving page is cancelled and report is not installed',async()=>{
  const f=fixture();await ready(f);const start=f.start();const pending=f.calls.at(-1);f.unmount();pending.resolve(report());await flush()
  const cancel=f.calls.at(-1);assert.equal(cancel.action,'scan.cancel');assert.equal(cancel.params.scanId,'one');cancel.resolve(report('cancelled'));await start
  assert.equal(f.report.value,null);assert.equal(f.timers.size,0)
})

test('completed report is recovered; group verification dispatches exact group ID, leaves running scan cancelled',async()=>{
  const f=fixture();await ready(f,report('complete'));assert.equal(f.report.value.state,'complete')
  const verify=f.verify({id:'group-key'});assert.equal(f.calls.at(-1).action,'scan.verify');assert.equal(f.calls.at(-1).params.groupId,'group-key');f.calls.at(-1).resolve(report());await verify
  await f.play('song');assert.deepEqual(f.plays,[[{id:'song',available:1}]])
  f.unmount();assert.equal(f.calls.at(-1).action,'scan.cancel');assert.equal(f.timers.size,0);f.calls.at(-1).resolve(report('cancelled'))
})

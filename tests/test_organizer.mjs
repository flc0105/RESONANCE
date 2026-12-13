import {ID} from '../frontend/src/extensions/album_organizer/index.js'
import {Mount,SettingsAction} from '../frontend/src/extensions/extension-contracts.js'
import {EditOperation} from '../frontend/src/features/metadata/metadata-editor.js'
import {ReleaseType,releaseTypes} from '../frontend/src/features/metadata/metadata-fields.js'
import {FieldStatus,MetadataAction,ProductMatch} from '../frontend/src/extensions/shared/catalog/contracts.js'
import * as editorResult from '../frontend/src/extensions/shared/catalog/editor-result.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {albumFields,trackFields} from '../frontend/src/features/metadata/metadata-fields.js'
import {loadExtensions,registeredActions,registeredPages} from '../frontend/src/extensions/registry.js'
import {extensionEntries} from './extension-fixture.mjs'
await loadExtensions(await extensionEntries())

const root='../frontend/src/extensions/album_organizer/'
const source=await readFile(new URL(root+'OrganizerDialog.vue',import.meta.url),'utf8')
const panel=await readFile(new URL(root+'../shared/catalog/MetadataPanel.vue',import.meta.url),'utf8')
const productFacts=await readFile(new URL(root+'../shared/catalog/ProductFacts.vue',import.meta.url),'utf8')
const productPresentation=new Function('defineProps','ProductMatch',productFacts.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')+'\nreturn {explicitAudioSpec,matchLabel,catalogAudioSpec}')(()=>{},ProductMatch)
const css=await readFile(new URL(root+'../shared/catalog/organizer.css',import.meta.url),'utf8')
const ref=value=>({value})
const confirmationSource=await readFile(new URL('../frontend/src/extensions/shared/catalog/isrc-confirmation.js',import.meta.url),'utf8')
const useIsrcConfirmation=new Function('ref',confirmationSource.replace(/^import .*\n/gm,'').replace('export function','function')+'\nreturn useIsrcConfirmation')(ref)
const group={id:'g',artist:'A',album:'B',source:'mora',year:'',count:10,native:{catalogs:['CAT'],trackIds:['ID']},warnings:[]}
function fixture(code=source,context={rootId:'r',path:'folder',name:'folder'},selectYear=true,report=null){
  const calls=[],events=[];let mount,dispose
  const deps={ID,Mount,SettingsAction,EditOperation,ReleaseType,releaseTypes,FieldStatus,MetadataAction,ProductMatch,...editorResult,ref,useIsrcConfirmation,albumFields,trackFields,computed:fn=>({get value(){return fn()}}),onMounted:fn=>mount=fn,onBeforeUnmount:fn=>dispose=fn,nextTick:async()=>{},defineProps:()=>({context,selectYear}),defineEmits:()=> (...args)=>{if(args[0]!=='busy')events.push(args)},
    dispatch:async(extension,action,params)=>{calls.push({extension,action,params:structuredClone(params)});switch(action){
      case 'report':return report
      case 'scan':return {id:'scan',groups:[group],roots:[],destination:{rootId:'r',rel:''},errors:[]}
      case 'preview':return {id:'plan',ready:!!params.edits.g.year,groups:[],errors:[]}
      case 'metadata.context':return {...group,providers:['apple','mora','qobuz'],providerDetails:[{id:'apple',enabled:true,label:'Apple Music JP'},{id:'mora',enabled:true,label:'mora',nativeSources:['mora'],defaultForUnspecified:true},{id:'qobuz',enabled:true,label:'Qobuz',nativeSources:['qobuz'],nativeLink:'qobuzId'}]}
      case 'metadata.search':return [{url:params.provider==='apple'?'https://music.apple.com/jp/album/test/1':'https://mora.jp/package/1/2/'}]
      case 'metadata.fetch':return params.provider==='apple'?{date:'2020-01-01',raw:'{"data":[]}',format:'json',filename:'1.json'}:{date:'2024-05-06',raw:'moraCallback({"title":"B"});',format:'jsonp',filename:'packageMeta.jsonp'}
      case 'execute':return {id:'job',state:'completed',completed:1,total:1}
      case 'settings.get':return {rules:[]}
      case 'settings.save':return {rules:params.rules}
    }}}
  if(code===panel){const props=deps.defineProps;deps.defineProps=()=>({...props(),request:(action,params,signal)=>deps.dispatch('album_organizer',action,params,signal)})}
  const script=code.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  const exports=code===source?'scan,destination,edits,plan,job,busy,settingsOpen,rules,metadataGroup,openSettings,addRule,saveRules,openMetadata,acceptYear,changeDestination,update,preview,execute':'provider,local,keyword,candidates,metadata,notice,noticeError,switchProvider,search,fetchMetadata,acceptYear,candidateYear'
  const state=new Function(...Object.keys(deps),script+'\nreturn {'+exports+'}')( ...Object.values(deps))
  return {state,calls,events,mount:()=>mount(),dispose:()=>dispose()}
}
test('Organizer exposes only folder organization; manager exposes edit mounts',()=>{
  assert.equal(registeredActions(['album_organizer'],'folder.actions')[0].label,'整理目录')
  assert.deepEqual(registeredActions(['album_organizer','online_metadata_manager'],'album.actions'),[]);assert.equal(registeredActions(['online_metadata_manager'],'album.meta.description')[0].label,'获取在线元数据')
  for(const mount of ['folder.actions','album.actions'])assert.deepEqual(registeredActions([],mount),[])
  for(const mount of ['track.actions','artist.actions'])assert.deepEqual(registeredActions(['album_organizer'],mount),[])
  assert.deepEqual(registeredPages(['album_organizer']),[])
  assert.match(source,/MusicLibraryPicker/);assert.match(source,/UiDialog/);assert.match(source,/<MetadataPanel/)
})
test('preview invalidation and explicit metadata year selection',async()=>{
  const {state,calls,mount,dispose}=fixture();await mount()
  assert.equal(state.plan.value.ready,false);await state.execute();assert.equal(calls.filter(c=>c.action==='execute').length,0)
  state.openMetadata(group);assert.equal(state.edits.value.g.year,'');state.acceptYear('2024');assert.equal(state.edits.value.g.year,'2024');assert.equal(state.plan.value,null)
  await state.preview();assert.equal(state.plan.value.ready,true)
  state.changeDestination({rootId:'t',rel:'out'});assert.equal(state.plan.value,null);await state.execute();assert.equal(calls.filter(c=>c.action==='execute').length,0)
  await state.preview();await state.execute();assert.deepEqual(calls.at(-1).params,{planId:'plan'});assert.equal(state.job.value.state,'completed');dispose()
})
test('source rule changes save and rescan; no reset',async()=>{
  const {state,calls,mount,dispose}=fixture();await mount();await state.openSettings();state.addRule();state.rules.value[0]={tag:'COMMENT',op:'starts_with',value:'store:',source:'Custom'};await state.saveRules()
  assert.deepEqual(calls.find(c=>c.action==='settings.save').params.rules,[{tag:'COMMENT',op:'starts_with',value:'store:',source:'Custom'}]);assert.equal(calls.filter(c=>c.action==='scan').length,2);assert.doesNotMatch(source,/resetRules|恢复默认规则|data.defaults/);dispose()
})
test('shared metadata panel preserves confirmation, clears stale results on provider switch',async()=>{
  const {state,calls,events,mount,dispose}=fixture(panel,{scanId:'scan',groupId:'g',source:'mora'});await mount();assert.equal(state.keyword.value,'A B');await state.search();assert.equal(calls.at(-1).params.keyword,'A B');assert.equal(state.notice.value,'找到 1 个商品')
  await state.fetchMetadata(state.candidates.value[0].url);assert.equal(state.notice.value,'已获取 mora 元数据');assert.equal(state.metadata.value.format,'jsonp');assert.deepEqual(events,[]);state.acceptYear();assert.deepEqual(events,[['year','2024']]);state.switchProvider('apple');assert.equal(state.metadata.value,null);assert.deepEqual(state.candidates.value,[]);await state.search();await state.fetchMetadata(state.candidates.value[0].url);assert.equal(state.candidateYear.value,'2020');assert.equal(state.metadata.value.format,'json');dispose()
})
test('Organizer year query and raw data download are shared',async()=>{
  const {state,calls,events,mount,dispose}=fixture(panel,{scanId:'scan',groupId:'g'},false);await mount();state.switchProvider('apple');await state.search();await state.fetchMetadata(state.candidates.value[0].url);state.acceptYear();assert.deepEqual(events,[]);assert.equal(calls.at(-1).params.groupId,'g');assert.equal(calls.at(-1).params.provider,'apple');dispose()
  assert.ok(panel.indexOf('v-if="metadata"')<panel.indexOf('v-for="c in candidates"'));assert.match(panel,/link.download=metadata.value.filename/);assert.match(panel,/new Blob\(\[metadata.value.raw\]/);assert.doesNotMatch(panel,/keyword=id|Catalog 或曲目 ID|点击用作关键词/)
})
test('floating notice and unknown mora spec preserved',()=>{
  assert.match(css,/\.organizer \.org-toast\{position:fixed;/);assert.doesNotMatch(css,/\.org-toast\{position:sticky/)
  assert.equal(productPresentation.explicitAudioSpec({bits:null,rate:44100}),'位深未知 / 44100 Hz');assert.equal(productPresentation.explicitAudioSpec({bits:16,rate:44100}),'16 bit / 44100 Hz');assert.equal(productPresentation.explicitAudioSpec({bits:0,rate:null}),'位深未知 / 采样率未知')
  assert.equal(productPresentation.explicitAudioSpec({codec:'AAC-LC',bitrate:320000,bits:null,rate:44100}),'AAC-LC 320 kbps / 44100 Hz')
  assert.equal(productPresentation.explicitAudioSpec({codec:'FLAC',bits:24,rate:48000}),'FLAC 24 bit / 48000 Hz')
  assert.equal(productPresentation.explicitAudioSpec({codec:null,bits:null,rate:44100}),'格式未知 位深未知 / 44100 Hz')
  assert.equal(productPresentation.matchLabel({match:ProductMatch.EXACT}),'Exact Match');assert.equal(productPresentation.matchLabel({match:ProductMatch.BEST_GUESS}),'Best Guess');assert.equal(productPresentation.matchLabel({}),'')
  assert.match(productFacts,/item\.catalog\?\?item\.catalogs\.join/)
})
test('matching tags stay inside both product titles and exact uses theme green',()=>{
  assert.match(panel,/<ProductFacts v-if="!descriptor\.localSource" :item="metadata" :descriptor="descriptor" detail>/)
  assert.match(panel,/<ProductFacts :item="c" :descriptor="descriptor"\/>/)
  const title=productFacts.match(/<strong class="org-product-title">[\s\S]*?<small v-if="matchLabel\(item\)"[^>]+>[^<]+<\/small><\/strong>/)
  assert.ok(title);assert.ok(title[0].includes('item.match===ProductMatch.EXACT'))
  assert.match(productFacts,/\.org-product-title\{display:flex;align-items:center;/)
  assert.match(productFacts,/\.org-match-tag\.org-match-exact\{color:var\(--green\)/)
})
test('already-organized files are labeled unchanged',()=>assert.match(source,/f\.unchanged\?'无需移动':f\.copy\?'复制':'移动'/))

test('download uses raw text and provider filename without executing JSONP',async()=>{
  const fn=panel.slice(panel.indexOf('function downloadMetadata()'),panel.indexOf('const candidateYear='))
  for(const [format,raw,filename] of [['jsonp','moraCallback({"title":"テスト"});','packageMeta.jsonp'],['json','{"data":[]}\n','123.json']]){
    let blob,clicked=false,removed=false,revoked=false
    const link={click(){clicked=true},remove(){removed=true}}
    const body={appendChild(value){assert.equal(value,link)}}
    const url={createObjectURL(value){blob=value;return 'blob:test'},revokeObjectURL(value){assert.equal(value,'blob:test');revoked=true}}
    new Function('metadata','top','document','URL','setTimeout',fn+'\ndownloadMetadata()')({value:{raw,format,filename}},{value:body},{body,createElement:()=>link},url,fn=>fn())
    assert.equal(link.download,filename);assert.equal(await blob.text(),raw);assert.ok(clicked&&removed&&revoked)
  }
})

test('reopening starts a fresh scan after a finished job but reconnects a running one',async()=>{
 const context={rootId:'r',path:'folder',name:'folder'}
 for(const state of ['completed','failed','running']){
  const f=fixture(source,context,true,{state,scope:context,completed:1,total:1});await f.mount()
  if(state==='running'){assert.equal(f.state.job.value.state,'running');assert.equal(f.calls.some(c=>c.action==='scan'),false)}
  else{assert.equal(f.state.job.value,null);assert.equal(f.state.scan.value.id,'scan');assert.equal(f.calls.filter(c=>c.action==='scan').length,1)}
  f.dispose()
 }
})

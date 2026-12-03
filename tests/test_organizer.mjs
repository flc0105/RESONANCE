import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {registeredActions,registeredPages} from '../frontend/src/extensions/registry.js'

const source=await readFile(new URL('../frontend/src/extensions/organizer/OrganizerDialog.vue',import.meta.url),'utf8')
const script=source.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
const ref=value=>({value})
function fixture(){
  const calls=[];let mount,dispose
  const group={id:'g',artist:'A',album:'B',source:'mora',year:'',count:10,catalogs:['CAT'],trackIds:['ID'],warnings:[]}
  const deps={ref,computed:fn=>({get value(){return fn()}}),onMounted:fn=>mount=fn,onBeforeUnmount:fn=>dispose=fn,
    nextTick:async()=>{},defineProps:()=>({context:{rootId:'r',path:'folder',name:'folder'}}),defineEmits:()=>()=>{},
    dispatch:async(extension,action,params)=>{calls.push({extension,action,params:structuredClone(params)});switch(action){
      case 'report':return null
      case 'scan':return {id:'scan',groups:[group],roots:[],destination:{rootId:'r',rel:''},errors:[]}
      case 'preview':return {id:'plan',ready:!!params.edits.g.year,groups:[],errors:[]}
      case 'mora.search':return [{url:'https://mora.jp/package/1/2/'}]
      case 'mora.metadata':return {date:'2024-05-06',rawJsonp:'moraCallback({"title":"B"});'}
      case 'execute':return {id:'job',state:'completed',completed:1,total:1}
      case 'settings.get':return {rules:[],defaults:[{tag:'comment',op:'starts_with',value:'store:',source:'Default'}]}
      case 'settings.save':return {rules:params.rules}
    }}}
  const state=new Function(...Object.keys(deps),script+'\nreturn {scan,destination,edits,plan,job,busy,settingsOpen,rules,defaults,resetRules,notice,noticeError,moraSpec,keyword,candidates,metadata,moraGroup,openSettings,addRule,saveRules,openMora,searchMora,fetchMora,acceptMora,changeDestination,update,preview,execute}')( ...Object.values(deps))
  return {state,calls,group,mount:()=>mount(),dispose:()=>dispose()}
}
test('Organizer contributes only the existing directory/root action',()=>{
  assert.equal(registeredActions(['organizer'],'folder.actions')[0].label,'整理目录')
  for(const mount of ['album.actions','track.actions','artist.actions'])assert.deepEqual(registeredActions(['organizer'],mount),[])
  assert.deepEqual(registeredPages(['organizer']),[])
  assert.match(source,/MusicLibraryPicker/);assert.match(source,/UiDialog/)
})
test('preview is invalidated by changes; mora candidates require explicit confirmation',async()=>{
  const {state,calls,group,mount,dispose}=fixture();await mount()
  assert.equal(state.plan.value.ready,false);await state.execute();assert.equal(calls.filter(c=>c.action==='execute').length,0)
  state.openMora(group);assert.equal(state.keyword.value,'A B');await state.searchMora();assert.equal(calls.at(-1).params.keyword,'A B');assert.equal(state.notice.value,'找到 1 个商品')
  await state.fetchMora(state.candidates.value[0].url);assert.equal(state.notice.value,'已获取 mora 元数据');assert.equal(state.metadata.value.rawJsonp,'moraCallback({"title":"B"});');assert.equal(state.edits.value.g.year,'');state.acceptMora();assert.equal(state.edits.value.g.year,'2024');assert.equal(state.plan.value,null)
  await state.preview();assert.equal(state.plan.value.ready,true)
  state.changeDestination({rootId:'t',rel:'out'});assert.equal(state.plan.value,null);await state.execute();assert.equal(calls.filter(c=>c.action==='execute').length,0)
  await state.preview();await state.execute();assert.deepEqual(calls.at(-1).params,{planId:'plan'});assert.equal(state.job.value.state,'completed');dispose()
})
test('source rule changes are saved and cause a fresh scan',async()=>{
  const {state,calls,mount,dispose}=fixture();await mount();await state.openSettings();state.addRule();state.rules.value[0]={tag:'COMMENT',op:'starts_with',value:'store:',source:'Custom'};await state.saveRules()
  assert.deepEqual(calls.find(c=>c.action==='settings.save').params.rules,[{tag:'COMMENT',op:'starts_with',value:'store:',source:'Custom'}]);assert.equal(calls.filter(c=>c.action==='scan').length,2);dispose()
})

test('mora name search, top metadata, raw download and editable defaults',async()=>{
  assert.doesNotMatch(source,/keyword=id|Catalog 或曲目 ID|点击用作关键词/)
  assert.ok(source.indexOf('v-if="metadata"') < source.indexOf('v-for="c in candidates"'))
  assert.match(source,/link.download='packageMeta.jsonp'/)
  assert.match(source,/new Blob\(\[metadata.value.rawJsonp\]/)
  const {state,mount,dispose}=fixture();await mount();await state.openSettings();state.resetRules();assert.equal(state.rules.value[0].source,'Default');state.rules.value[0].source='Edited';assert.equal(state.defaults.value[0].source,'Default');dispose()
})

test('mora feedback does not occupy a form row; unknown audio spec is explicit',()=>{
  assert.match(source,/\.organizer \.org-toast\{position:fixed;/)
  assert.doesNotMatch(source,/\.org-toast\{position:sticky/)
  const {state}=fixture()
  assert.equal(state.moraSpec({bits:null,rate:44100}),'位深未知 / 44100 Hz')
  assert.equal(state.moraSpec({bits:16,rate:44100}),'16 bit / 44100 Hz')
  assert.equal(state.moraSpec({bits:0,rate:null}),'位深未知 / 采样率未知')
})

test('already-organized files are labeled as unchanged in the preview',()=>{
  assert.match(source,/f\.unchanged\?'无需移动':f\.copy\?'复制':'移动'/)
})

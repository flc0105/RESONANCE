import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const source=path=>readFileSync(new URL('../../../frontend/src/'+path,import.meta.url),'utf8')
const shared=name=>source('shared/ui/'+name+'.vue')
const ref=value=>({value})
const computed=fn=>typeof fn==='function'?{get value(){return fn()}}:{get value(){return fn.get()},set value(v){fn.set(v)}}
function setup(name,props,result){
  const events=[],exposed={},code=shared(name).match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  const value=new Function('defineProps','defineEmits','defineExpose','ref','computed',code+'\nreturn '+result)(()=>props,()=> (...args)=>events.push(args),v=>Object.assign(exposed,v),ref,computed)
  return {...value,events,exposed}
}
test('shared pagination keeps a bounded one-based selection, numeric gaps and disabled behavior',()=>{
  const props={page:1,pages:2,numbered:true,disabled:false},p=setup('UiPagination',props,'{go,numbers}')
  assert.deepEqual(p.numbers.value,[1,2]);p.go(0);p.go(1);p.go(3);assert.deepEqual(p.events,[]);p.go(2);assert.deepEqual(p.events,[['change',2]])
  props.pages=24;assert.deepEqual(p.numbers.value,[1,2,'gap-24',24]);props.page=12;assert.deepEqual(p.numbers.value,[1,'gap-11',11,12,13,'gap-24',24]);p.go(13);props.disabled=true;p.go(24);assert.deepEqual(p.events,[['change',2],['change',13]])
  props.page=24;assert.deepEqual(p.numbers.value,[1,'gap-23',23,24])
})
test('shared search preserves model, native input focus and caller-owned submit and clear',()=>{
  const props={modelValue:'Aimer'},s=setup('UiSearchField',props,'{input,value,focus}')
  assert.equal(s.value.value,'Aimer');s.value.value='';assert.deepEqual(s.events,[['update:modelValue','']]);assert.equal(props.modelValue,'Aimer');props.modelValue='Pastoral';assert.equal(s.value.value,'Pastoral');let focused=0;s.input.value={focus(){focused++}};s.exposed.focus();assert.equal(focused,1);s.input.value=null;s.focus()
  const text=shared('UiSearchField');assert.match(text,/@submit.prevent="emit\('submit'\)"/);assert.match(text,/@click="emit\('clear'\)"/);assert.match(text,/@input="emit\('input',\$event\)"/);assert.match(text,/<slot name="prefix"\/>/)
})
test('choice group only emits an existing choice when enabled, including reselection',()=>{
  const props={items:[{id:'a'},{id:'b'}],modelValue:'a',disabled:false},c=setup('UiChoiceGroup',props,'{select}')
  c.select('missing');c.select('a');c.select('b');props.disabled=true;c.select('a');assert.deepEqual(c.events,[['update:modelValue','a'],['update:modelValue','b']]);assert.equal(props.modelValue,'a')
})
test('native progress distinguishes zero from indeterminate progress',()=>{
  const text=shared('UiProgress');assert.match(text,/<progress :value="value==null\?undefined:value" :max="max"\/>/)
})


test('shared field and select focus indicators stay within scrollable content bounds',()=>{
  const runtime=source('shared/styles/runtime.css'),ui=source('shared/styles/ui.css')
  assert.match(runtime,/\.field:focus-visible\{outline:1px solid var\(--accent\);outline-offset:-1px\}/)
  assert.match(ui,/\.ui-select:focus-visible\{outline:1px solid var\(--accent\);outline-offset:-1px\}/)
  for(const selector of ['.live-app .field.search-field:focus,.live-app .live-search:focus-within','.track-search-form:focus-within']){
    const rule=ui.split(selector+'{')[1]?.split('}')[0]||''
    assert.match(rule,/border-color:var\(--accent\)/)
    assert.match(rule,/box-shadow:inset 0 0 0 1px/)
  }
})

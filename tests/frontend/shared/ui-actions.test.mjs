import test from 'node:test'
import assert from 'node:assert/strict'
import {src,script,instantiate,ref,computed} from '../fixtures/ui-action-fixture.mjs'

test('action menu anchors in viewport, ignores disabled items, dismisses and restores focus',async()=>{
  const calls=[],listeners=new Map();let dismiss,unmount,focused=0,cleanup=0
  const button={getBoundingClientRect:()=>({right:310,top:580,bottom:614}),focus:()=>focused++}
  const first={focus:()=>calls.push('focus item')}
  const win={innerHeight:640,addEventListener:(n,f)=>listeners.set(n,f),removeEventListener:n=>listeners.delete(n)}
  const menu=instantiate(await src('shared/ui/UiActionMenu.vue'),{ref,nextTick:async()=>{},onBeforeUnmount:f=>unmount=f,useId:()=>1,watch:()=>{},defineProps:()=>({items:[]}),defineEmits:()=> (...a)=>calls.push(a),listenForMenuDismiss:x=>{dismiss=x;return ()=>cleanup++},window:win,document:{documentElement:{clientWidth:320},activeElement:first}},'{anchor,popup,opened,position,open,select,key,scroll}')
  menu.anchor.value={querySelector:()=>button,contains:x=>x===button};menu.popup.value={scrollHeight:180,querySelectorAll:()=>[first],contains:()=>false}
  await menu.open();assert.equal(menu.opened.value,true);assert.equal(menu.position.value.bottom,'65px');assert.equal(menu.position.value.left,'126px');assert.equal(listeners.size,2)
  menu.select({disabled:true,key:'delete'});assert.ok(menu.opened.value);menu.select({key:'edit'});assert.equal(menu.opened.value,false);assert.deepEqual(calls.at(-1),['select','edit']);assert.equal(focused,1);assert.equal(listeners.size,0)
  await menu.open();menu.scroll({target:{contains:()=>false}});assert.equal(menu.opened.value,true);dismiss.escape({preventDefault(){}});assert.equal(menu.opened.value,false);assert.equal(focused,2)
  await menu.open();dismiss.outside({target:button});assert.equal(menu.opened.value,true);dismiss.outside({target:{}});assert.equal(menu.opened.value,false);await menu.open();unmount();assert.equal(listeners.size,0);assert.equal(cleanup,4)
})


test('shared dialog dismisses only a complete outside pointer gesture',async()=>{
 const text=await src('shared/ui/UiDialog.vue'),calls=[],props={busy:false}
 const d=instantiate(text,{ref,watch:()=>{},nextTick:async()=>{},onBeforeUnmount:()=>{},useId:()=>1,defineProps:()=>props,defineEmits:()=> (...a)=>calls.push(a)},'{el,pointerDown,pointerUp,backdrop,resetBackdrop,close}')
 const dialog={getBoundingClientRect:()=>({left:100,right:700,top:100,bottom:500})};d.el.value=dialog
 const outside={target:dialog,clientX:30,clientY:200,pointerId:1,isPrimary:true,button:0}
 const inside={...outside,target:{},clientX:200}
 d.pointerDown(inside);d.pointerUp(outside);d.backdrop(outside);assert.equal(calls.length,0)
 d.pointerDown(outside);d.pointerUp(inside);d.backdrop(outside);assert.equal(calls.length,0)
 d.pointerDown(outside);d.resetBackdrop();d.pointerUp(outside);d.backdrop(outside);assert.equal(calls.length,0)
 d.pointerDown(outside);d.pointerUp({...outside,pointerId:2});d.backdrop(outside);assert.equal(calls.length,0)
 props.busy=true;d.pointerDown(outside);d.pointerUp(outside);d.backdrop(outside);assert.equal(calls.length,0)
 props.busy=false;d.pointerDown(outside);d.pointerUp(outside);d.backdrop(outside);assert.deepEqual(calls,[['update:modelValue',false]])
 assert.match(text,/@pointerdown="pointerDown"/);assert.match(text,/@click.self="backdrop"/)
})

test('open dialogs track the visible viewport and release listeners on close',async()=>{
 const listeners=new Map(),values=new Map(),props={modelValue:true}
 const viewport={height:780,offsetTop:0,addEventListener:(name,fn)=>listeners.set(name,fn),removeEventListener:(name,fn)=>{assert.equal(listeners.get(name),fn);listeners.delete(name)}}
 let change,cleanup
 const {el}=instantiate(await src('shared/ui/UiDialog.vue'),{ref,watch:(_,fn)=>change=fn,nextTick:async()=>{},onBeforeUnmount:()=>{},useId:()=>1,defineProps:()=>props,defineEmits:()=>()=>{},window:{visualViewport:viewport},document:{activeElement:null}},'{el}')
 el.value={style:{setProperty:(key,value)=>values.set(key,value)},showModal(){this.open=true},close(){this.open=false},querySelector:()=>null}
 await change(true,false,fn=>cleanup=fn)
 assert.equal(values.get('--dialog-height'),'780px')
 viewport.height=320;listeners.get('resize')()
 viewport.offsetTop=90;listeners.get('scroll')()
 assert.equal(values.get('--dialog-height'),'320px')
 assert.equal(values.get('--dialog-top'),'90px')
 props.modelValue=false;cleanup();await change(false,true)
 assert.equal(listeners.size,0);assert.equal(el.value.open,false)
})



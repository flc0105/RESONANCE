import test from 'node:test'
import assert from 'node:assert/strict'
import {installContextHold} from '../../../frontend/src/shared/ui/context-hold.js'

function fixture(){
  const listeners=new Map(),timers=new Map();let seq=0,opened=0,tapped=0,cleared=0;const selection={isCollapsed:true,anchorNode:null,focusNode:null,removeAllRanges(){cleared++;this.isCollapsed=true}}
  const doc={addEventListener:(n,f)=>listeners.set(n,f),removeEventListener:n=>listeners.delete(n)}
  const win={getSelection:()=>selection,addEventListener(){},removeEventListener(){},setTimeout:f=>{timers.set(++seq,f);return seq},clearTimeout:n=>timers.delete(n),MouseEvent:class {constructor(type,o){this.type=type;Object.assign(this,o)}}}
  const target={isConnected:true,contains:e=>e===target,closest:s=>s==='[data-context-hold]'?target:null,dispatchEvent:e=>{e.target=target;fire('contextmenu',e)}}
  function fire(type,props={}){const e={target,pointerType:'touch',isPrimary:true,pointerId:1,clientX:20,clientY:40,preventDefault(){this.prevented=true},stopImmediatePropagation(){this.stopped=true},...props};listeners.get(type)?.(e);if(!e.stopped){if(type==='contextmenu')opened++;if(type==='click')tapped++}return e}
  // A synthetic event must retain identity through the capture listener.
  target.dispatchEvent=e=>{e.target=target;e.preventDefault=()=>{};e.stopImmediatePropagation=()=>{e.stopped=true};listeners.get(e.type)?.(e);if(!e.stopped)opened++}
  const dispose=installContextHold(doc,win)
  return {fire,flush:()=>{for(const [id,f] of [...timers]){timers.delete(id);f()}},dispose,counts:()=>[opened,tapped],target,listeners,selection,cleared:()=>cleared}
}
test('long press emits one context menu and suppresses its trailing tap',()=>{
  const f=fixture();f.fire('pointerdown');assert.ok(f.fire('contextmenu').prevented);f.flush();assert.deepEqual(f.counts(),[1,0]);f.fire('pointerup');assert.ok(f.fire('contextmenu').prevented);assert.ok(f.fire('click').prevented);assert.deepEqual(f.counts(),[1,0]);f.fire('pointerdown');f.fire('pointerup');f.fire('click');assert.deepEqual(f.counts(),[1,1]);f.dispose();assert.equal(f.listeners.size,0)
})
test('tap, drag, scroll, cancellation, multi-touch and mouse preserve existing behavior',()=>{
  const f=fixture();f.fire('pointerdown');f.fire('pointerup');f.flush();f.fire('click');assert.deepEqual(f.counts(),[0,1]);for(const [type,args] of [['pointermove',{clientY:80}],['scroll',{}],['pointercancel',{}],['pointerdown',{pointerId:2,isPrimary:false}]]){f.fire('pointerdown');f.fire(type,args);f.flush();assert.equal(f.counts()[0],0)}f.fire('pointerdown',{pointerType:'mouse'});f.flush();f.fire('contextmenu',{pointerType:'mouse'});assert.equal(f.counts()[0],1);f.dispose()
})
test('text controls and disconnected context nodes are ignored',()=>{
  const f=fixture();f.fire('pointerdown',{target:{closest:s=>s==='[data-context-hold]'?f.target:{}}});f.flush();assert.deepEqual(f.counts(),[0,0]);f.fire('pointerdown');f.target.isConnected=false;f.flush();assert.deepEqual(f.counts(),[0,0]);f.dispose()
})

test('native selection and drag are suppressed only during a touch on a context target',()=>{
  const f=fixture();assert.equal(f.fire('selectstart').prevented,undefined);f.fire('pointerdown',{pointerType:'mouse'});assert.equal(f.fire('dragstart').prevented,undefined)
  f.fire('pointerdown');assert.ok(f.fire('selectstart').prevented);assert.ok(f.fire('dragstart').prevented)
  const outside={closest:()=>null};assert.equal(f.fire('selectstart',{target:outside}).prevented,undefined)
  f.selection.isCollapsed=false;f.selection.anchorNode=f.target;f.flush();assert.equal(f.cleared(),1);f.fire('pointerup');assert.equal(f.fire('dragstart').prevented,undefined);f.dispose()
})
test('unrelated selection and editable controls are left alone',()=>{
  const f=fixture();f.selection.isCollapsed=false;f.selection.anchorNode={};f.fire('pointerdown');f.flush();assert.equal(f.cleared(),0);f.fire('pointerup');f.fire('pointerdown',{target:{closest:s=>s==='[data-context-hold]'?f.target:{}}});assert.equal(f.fire('selectstart').prevented,undefined);f.flush();assert.equal(f.counts()[0],1);f.dispose()
})

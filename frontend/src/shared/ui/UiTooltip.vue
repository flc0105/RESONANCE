<script setup>
import {ref,useId,nextTick,onBeforeUnmount,watch} from 'vue'
const props=defineProps({label:{type:String,default:'Details'},followPointer:Boolean,disabled:Boolean,focusable:{type:Boolean,default:true},block:Boolean,anchorCursor:{type:String,default:null}})
const emit=defineEmits(['dismiss'])
const id=useId(),anchor=ref(null),popup=ref(null),open=ref(false),inside=ref(false),position=ref({}),target=ref('body'),pointer=ref(null)
let timer=null,pinned=false
function cancel(){clearTimeout(timer);timer=null}
function place(){
  const r=anchor.value?.getBoundingClientRect();if(!r)return
  const w=document.documentElement.clientWidth,h=window.innerHeight
  if(props.followPointer&&pointer.value){
    const width=Math.min(190,Math.max(0,w-16)),height=popup.value?.offsetHeight||72
    const left=Math.max(8,Math.min(pointer.value.x+14,w-width-8))
    const top=pointer.value.y+height+14<=h-8?pointer.value.y+14:Math.max(8,pointer.value.y-height-12)
    position.value={left:left+'px',top:top+'px',width:width+'px',maxHeight:Math.max(48,h-16)+'px'}
    return
  }
  const width=Math.min(270,w-16),height=popup.value?.offsetHeight||100,right=w-r.right-12,left=r.left-12
  if(right>=width||left>=width){position.value={left:(right>=width?r.right+8:r.left-width-8)+'px',top:Math.max(8,Math.min(r.top,h-height-8))+'px',width:width+'px'}}
  else {const up=r.top>h-r.bottom;position.value={left:Math.max(8,Math.min(r.left,w-width-8))+'px',width:width+'px',maxHeight:Math.max(48,Math.min(180,up?r.top-14:h-r.bottom-14))+'px',...(up?{bottom:h-r.top+6+'px'}:{top:r.bottom+6+'px'})}}
}
function outside(e){if(!anchor.value?.contains(e.target)&&!popup.value?.contains(e.target))dismiss()}
function key(e){if(e.key==='Escape'&&open.value){e.stopPropagation();dismiss()}}
function listen(on){const fn=on?'addEventListener':'removeEventListener';document[fn]('pointerdown',outside,true);document[fn]('keydown',key,true);window[fn]('resize',place);window[fn]('scroll',scrolled,true)}
function scrolled(e){if(!popup.value?.contains(e.target))place()}
async function show(){cancel();if(props.disabled||open.value)return;target.value=anchor.value?.closest('dialog[open]')||'body';place();open.value=true;listen(true);await nextTick();if(open.value)place()}
function dismiss(){cancel();pinned=false;pointer.value=null;if(!open.value)return;open.value=false;listen(false);emit('dismiss')}
function leave(){inside.value=false;cancel();if(!pinned)timer=setTimeout(()=>{if(!anchor.value?.matches(':focus-visible')&&!popup.value?.contains(document.activeElement))dismiss()},180)}
function move(e){if(!props.followPointer)return;pointer.value={x:e.clientX,y:e.clientY};if(open.value)place()}
function enter(e){inside.value=true;if(e.pointerType==='mouse'&&!props.disabled){move(e);show()}}
function focused(e){if(!props.disabled&&e.target.matches(':focus-visible'))show()}
function blur(e){if(!popup.value?.contains(e.relatedTarget)&&!anchor.value?.contains(e.relatedTarget))leave()}
function tap(e){if(e.pointerType!=='mouse'){inside.value=true;if(props.disabled)return;move(e);if(pinned)dismiss();else{pinned=true;show()}}}
watch(()=>props.disabled,disabled=>{if(disabled)dismiss();else if(inside.value)show()})
onBeforeUnmount(dismiss)
</script>
<template>
  <div ref="anchor" class="ui-tooltip-anchor" :class="{'ui-tooltip-anchor-block':props.block}" :style="props.anchorCursor?{cursor:props.anchorCursor}:undefined" :tabindex="props.focusable?0:-1" :aria-label="props.label" :aria-describedby="open?id:undefined" @pointerenter="enter" @pointermove="move" @pointerleave="leave" @focusin="focused" @focusout="blur" @pointerup="tap"><slot/></div>
  <Teleport :to="target"><div v-if="open" :id="id" ref="popup" role="tooltip" class="ui-tooltip-content" :style="position" @pointerenter="cancel" @pointerleave="leave" @focusout="blur"><slot name="content"/></div></Teleport>
</template>
<style scoped>
.ui-tooltip-anchor{display:block;width:fit-content;max-width:100%;outline-offset:4px;border-radius:4px;cursor:help}.ui-tooltip-anchor.ui-tooltip-anchor-block{display:flex;flex:1 1 auto;flex-direction:column;width:100%;min-width:0;min-height:0}.ui-tooltip-content{position:fixed;z-index:260;box-sizing:border-box;display:grid;gap:5px;max-height:min(180px,calc(100dvh - 24px));overflow:auto;padding:10px 12px;background:var(--surface);color:var(--text);border:1px solid var(--line2);border-radius:8px;box-shadow:0 4px 16px #0003;font-size:12px;font-weight:400;line-height:1.5;overflow-wrap:anywhere;user-select:text;pointer-events:auto}
</style>

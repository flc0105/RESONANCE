<script setup>
import {ref,watch,nextTick,onBeforeUnmount,useId} from 'vue'
import {X} from 'lucide-vue-next'
const props=defineProps({modelValue:Boolean,title:{type:String,required:true},description:String,busy:Boolean,dialogClass:String})
const emit=defineEmits(['update:modelValue'])
const el=ref(null),uid=useId();let opener=null,backdropPointer=null,backdropClick=false
function outside(e){
  if(e.target!==el.value||!el.value)return false
  const r=el.value.getBoundingClientRect()
  return e.clientX<r.left||e.clientX>=r.right||e.clientY<r.top||e.clientY>=r.bottom
}
function pointerDown(e){backdropClick=false;backdropPointer=e.isPrimary&&e.button===0&&outside(e)?e.pointerId:null}
function pointerUp(e){backdropClick=backdropPointer!==null&&backdropPointer===e.pointerId&&outside(e);backdropPointer=null}
function resetBackdrop(){backdropPointer=null;backdropClick=false}
function backdrop(e){const shouldClose=backdropClick&&outside(e);resetBackdrop();if(shouldClose)close()}
function close(){if(!props.busy)emit('update:modelValue',false)}
watch(()=>props.modelValue,async (open,_,onCleanup)=>{
  await nextTick()
  resetBackdrop()
  const dialog=el.value
  if(!dialog||open!==props.modelValue)return
  if(!open){
    if(dialog.open){dialog.close();opener?.focus?.()}
    return
  }
  // A mobile keyboard can shrink or pan the visual viewport without changing dvh.
  const viewport=window.visualViewport
  if(viewport){
    function fit(){
      dialog.style.setProperty('--dialog-height',viewport.height+'px')
      dialog.style.setProperty('--dialog-top',viewport.offsetTop+'px')
    }
    fit()
    viewport.addEventListener('resize',fit)
    viewport.addEventListener('scroll',fit)
    onCleanup(()=>{
      viewport.removeEventListener('resize',fit)
      viewport.removeEventListener('scroll',fit)
    })
  }
  if(!dialog.open){
    opener=document.activeElement
    dialog.showModal()
    await nextTick()
    el.value?.querySelector('[data-autofocus]')?.focus()
  }
},{immediate:true,flush:'post'})
onBeforeUnmount(()=>{if(el.value?.open)el.value.close()})
</script>
<template><Teleport to="body"><dialog ref="el" class="ui-dialog" :class="dialogClass" :aria-labelledby="uid" @cancel.prevent="close" @pointerdown="pointerDown" @pointerup="pointerUp" @pointercancel="resetBackdrop" @click.self="backdrop"><div class="ui-dialog-inner"><header class="ui-dialog-head" :class="{'ui-dialog-head-with-actions':$slots['header-actions']}"><div><h2 :id="uid">{{title}}</h2><p v-if="description">{{description}}</p></div><slot name="header-actions"/><button type="button" class="icon-btn" aria-label="关闭" :disabled="busy" @click="close"><X class="ic"/></button></header><div class="ui-dialog-content"><slot/></div><footer v-if="$slots.footer" class="ui-dialog-footer"><slot name="footer"/></footer></div></dialog></Teleport></template>
<style scoped>
.ui-dialog-head-with-actions{align-items:center;gap:4px}
.ui-dialog-head-with-actions>div{flex:1;min-width:0;margin-right:8px}
</style>

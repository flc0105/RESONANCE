<script setup>
import {ref,watch,nextTick,onBeforeUnmount} from 'vue'
import {X} from 'lucide-vue-next'
import IconButton from '../IconButton.vue'
const props=defineProps({modelValue:Boolean,src:String,alt:{type:String,default:''}})
const emit=defineEmits(['update:modelValue'])
const layer=ref(null)
let opener=null
function close(){emit('update:modelValue',false)}
function focusClose(){layer.value?.querySelector('button')?.focus({preventScroll:true})}
function keepFocus(e){if(layer.value&&!layer.value.contains(e.target))focusClose()}
function release(){
  document.removeEventListener('focusin',keepFocus)
  if(opener?.isConnected)opener.focus({preventScroll:true})
  opener=null
}
watch(()=>props.modelValue,async open=>{
  if(!open){release();return}
  opener=document.activeElement
  await nextTick()
  if(!props.modelValue||!layer.value)return
  document.addEventListener('focusin',keepFocus)
  focusClose()
},{immediate:true})
onBeforeUnmount(release)
</script>
<template>
  <Teleport to="body">
    <div v-if="modelValue" ref="layer" class="ui-image-overlay" role="dialog" aria-modal="true" :aria-label="alt||'图片预览'" @click.self="close" @keydown.esc.stop.prevent="close" @keydown.tab.prevent="focusClose">
      <img class="ui-image-overlay-photo" :src="src" :alt="alt" draggable="false">
      <IconButton class="ui-image-overlay-close" :icon="X" label="关闭" @click="close"/>
    </div>
  </Teleport>
</template>
<style scoped>
.ui-image-overlay{position:fixed;inset:0;z-index:2000;display:grid;place-items:center;grid-template:minmax(0,1fr)/minmax(0,1fr);padding: max(16px,env(safe-area-inset-top)) max(16px,env(safe-area-inset-right)) max(16px,env(safe-area-inset-bottom)) max(16px,env(safe-area-inset-left));background:var(--bg);background:color-mix(in srgb,var(--bg) 94%,transparent);color:var(--text);overflow:hidden;overscroll-behavior:contain;cursor:zoom-out}
.ui-image-overlay-photo{display:block;width:auto;height:auto;max-width:100%;max-height:100%;object-fit:contain;cursor:default;user-select:none}
.ui-image-overlay-close{position:absolute;top:max(16px,env(safe-area-inset-top));right:max(16px,env(safe-area-inset-right));width:40px;height:40px;border:1px solid var(--line2);border-radius:50%;background:var(--surface);color:var(--text);cursor:pointer}
.ui-image-overlay-close:hover{background:var(--surface2);color:var(--accent)}
.ui-image-overlay-close:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
</style>

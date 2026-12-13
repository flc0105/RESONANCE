<script setup>
import {ref,onMounted,onBeforeUnmount,nextTick,watch} from 'vue'
import {ImagePlus,Upload,Download} from 'lucide-vue-next'
import {listenForMenuDismiss} from './dismiss-menu'
const props=defineProps({src:String,alt:String,downloadUrl:String,downloadName:String,editable:Boolean,busy:Boolean,accept:String})
const emit=defineEmits(['choose'])
const root=ref(null),picker=ref(null),opened=ref(false),trigger=ref(null),menu=ref(null),position=ref({})
let dispose
function close(restore=false){opened.value=false;if(restore)trigger.value?.focus({preventScroll:true})}
function scrolled(e){if(opened.value&&!menu.value?.contains(e.target))close()}
function resized(){close()}
onMounted(()=>{
  dispose=listenForMenuDismiss({outside:e=>{if(!root.value?.contains(e.target)&&!menu.value?.contains(e.target))close()},escape:()=>{if(opened.value)close(true)}})
  window.addEventListener('resize',resized);window.addEventListener('scroll',scrolled,true)
})
onBeforeUnmount(()=>{dispose?.();window.removeEventListener('resize',resized);window.removeEventListener('scroll',scrolled,true)})
watch(()=>[props.src,props.editable,props.busy],()=>close())
async function showMenu(event){
  if(props.busy||(!props.editable&&!props.downloadUrl))return
  const rect=trigger.value.getBoundingClientRect()
  const keyboard=event.type==='click'&&event.detail===0||event.clientX===0&&event.clientY===0
  const x=keyboard?rect.left+rect.width/2:event.clientX,y=keyboard?rect.top+rect.height/2:event.clientY
  position.value={left:`${x}px`,top:`${y}px`,visibility:'hidden'};opened.value=true
  await nextTick();if(!opened.value||!menu.value)return
  const {width,height}=menu.value.getBoundingClientRect(),vw=document.documentElement.clientWidth,vh=window.innerHeight
  position.value={left:`${Math.max(4,Math.min(x,vw-width-4))}px`,top:`${Math.max(4,Math.min(y,vh-height-4))}px`}
  if(keyboard)menu.value.querySelector('button,a')?.focus({preventScroll:true})
}
function activate(event){if(props.busy)return;if(opened.value){close();return}if(props.downloadUrl)showMenu(event);else if(props.editable)picker.value?.click()}
function choose(){close();picker.value?.click()}
</script>
<template><div ref="root" class="ui-image-file"><input ref="picker" type="file" :accept="accept" :disabled="!editable||busy" hidden @change="emit('choose',$event)"><button ref="trigger" type="button" class="ui-image-trigger" :class="{'ui-image-empty':!src}" :disabled="busy||(!editable&&!downloadUrl)" :aria-expanded="opened" aria-label="图片操作" title="点击图片进行导入或导出" @click="activate" data-context-hold @contextmenu.prevent="showMenu"><img v-if="src" :src="src" :alt="alt"><span v-else class="ui-image-placeholder"><ImagePlus class="ic"/><span>{{editable?'点击选择图片':'No preview'}}</span></span></button><Teleport to="body"><div v-if="opened" ref="menu" :style="position" class="ui-image-menu" role="group" aria-label="图片操作菜单"><button v-if="editable" type="button" @click="choose"><Upload class="ic"/>替换图片</button><a v-if="downloadUrl" :href="downloadUrl" :download="downloadName||undefined" @click="close()"><Download class="ic"/>导出原图</a></div></Teleport></div></template>
<style scoped>
.ui-image-file{position:relative;min-width:0;text-align:center}.ui-image-trigger{display:block;width:100%;padding:0;border:0;background:none;color:inherit;cursor:pointer;text-align:center;border-radius:7px}.ui-image-trigger:focus-visible{outline:2px solid var(--accent);outline-offset:3px}.ui-image-trigger:disabled{cursor:default}.ui-image-trigger img{display:block;margin:auto;max-width:100%;object-fit:contain}.ui-image-placeholder{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;min-height:170px;border:1px dashed var(--line2);border-radius:8px;color:var(--muted);font-size:12px}.ui-image-placeholder .ic{width:34px;height:34px}.ui-image-menu{position:fixed;z-index:2000;max-width:calc(100vw - 8px);display:grid;gap:3px;min-width:145px;padding:5px;border:1px solid var(--line2);border-radius:8px;background:var(--surface);box-shadow:0 6px 22px #0004}.ui-image-menu button,.ui-image-menu a{display:flex;align-items:center;gap:8px;padding:9px 12px;border:0;border-radius:5px;background:none;color:inherit;text-align:left;text-decoration:none;white-space:nowrap;font-size:12px;cursor:pointer}.ui-image-menu button:hover,.ui-image-menu a:hover{background:color-mix(in srgb,var(--accent) 15%,transparent)}
</style>

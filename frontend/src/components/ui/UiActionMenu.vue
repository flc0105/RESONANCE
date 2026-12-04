<script setup>
import {ref,nextTick,onBeforeUnmount,useId,watch} from 'vue'
import {Ellipsis,Check} from 'lucide-vue-next'
import IconButton from '../IconButton.vue'
import {listenForMenuDismiss} from './dismiss-menu.js'
const props=defineProps({items:{type:Array,required:true},label:{type:String,default:'更多操作'},disabled:Boolean,icon:[Object,Function],active:Boolean,outlined:Boolean,primary:Boolean})
const emit=defineEmits(['select'])
const id=useId(),anchor=ref(null),popup=ref(null),opened=ref(false),position=ref({})
let dismiss,point=null
function trigger(){return anchor.value?.querySelector('button')||anchor.value?.closest('a')}
function place(){
  const r=point?{left:point.x,right:point.x,top:point.y,bottom:point.y}:trigger()?.getBoundingClientRect();if(!r)return
  const w=document.documentElement.clientWidth,h=window.innerHeight,width=Math.min(184,w-16)
  const below=h-r.bottom-12,above=r.top-12,up=below<(popup.value?.scrollHeight||160)&&above>below
  position.value={left:Math.max(8,Math.min(point?r.left:r.right-width,w-width-8))+'px',width:width+'px',maxHeight:Math.max(0,up?above:below)+'px',...(up?{bottom:h-r.top+5+'px',top:'auto'}:{top:r.bottom+5+'px',bottom:'auto'})}
}
function close(restore=false){if(!opened.value)return;opened.value=false;point=null;dismiss?.();dismiss=null;window.removeEventListener('resize',place);window.removeEventListener('scroll',scroll,true);if(restore)trigger()?.focus({preventScroll:true})}
// Only ancestor scrolling can move the anchor; lyric auto-scroll is independent.
function scroll(e){if(!popup.value?.contains(e.target)&&(e.target===window||e.target===document||e.target?.contains?.(anchor.value)))close()}
function outside(e){if(!anchor.value?.contains(e.target)&&!popup.value?.contains(e.target))close()}
function entries(){return [...(popup.value?.querySelectorAll('button:not(:disabled)')||[])]}
async function open(){if(opened.value||props.disabled)return;place();opened.value=true;dismiss=listenForMenuDismiss({outside,escape:e=>{e.preventDefault();close(true)}});window.addEventListener('resize',place);window.addEventListener('scroll',scroll,true);await nextTick();if(opened.value){place();entries()[0]?.focus({preventScroll:true})}}
function contextMenu(event){if(props.disabled)return;close();point={x:event.clientX,y:event.clientY};open()}
function select(item){if(item.disabled)return;close(true);emit('select',item.key)}
function key(e){const a=entries();if(e.key==='Tab'){close(true);return}if(!a.length||!['ArrowDown','ArrowUp','Home','End'].includes(e.key))return;e.preventDefault();const i=a.indexOf(document.activeElement);a[e.key==='Home'?0:e.key==='End'?a.length-1:(i+(e.key==='ArrowDown'?1:-1)+a.length)%a.length]?.focus()}
watch(()=>props.disabled,v=>{if(v)close()})
onBeforeUnmount(()=>close())
</script>
<template>
  <span v-if="$slots.context" ref="anchor" class="action-menu-context" data-context-hold @contextmenu.prevent.stop="contextMenu"><slot name="context"/></span>
  <span v-else ref="anchor" class="action-menu-anchor" :class="{outlined}"><IconButton :icon="icon||Ellipsis" :class="{btn:primary,primary}" :label="label" :disabled="disabled" :active="opened||active" aria-haspopup="menu" :aria-expanded="opened" :aria-controls="opened?id:undefined" @click="opened?close(true):open()" @keydown.down.prevent="open()" @keydown.up.prevent="open()"/></span>
  <Teleport to="body"><div v-if="opened" :id="id" ref="popup" class="menu-pop track-floating-menu action-menu-popup" :style="position" role="menu" :aria-label="label" @keydown="key"><button v-for="item in items" :key="item.key" type="button" :role="typeof item.checked==='boolean'?'menuitemcheckbox':'menuitem'" :aria-checked="typeof item.checked==='boolean'?item.checked:undefined" :disabled="item.disabled" :class="{'error-text':item.danger}" @click="select(item)"><component :is="item.icon" class="ic"/><span>{{item.label}}</span><Check v-if="item.checked" class="ic action-menu-check"/></button><div v-if="$slots.footer" class="action-menu-footer" role="group"><slot name="footer"/></div></div></Teleport>
</template>
<style scoped>
.action-menu-context{display:contents}.action-menu-anchor{display:inline-flex;align-items:center;flex:none}.action-menu-anchor.outlined :deep(.icon-btn){width:36px;height:34px;border:1px solid var(--line2);border-radius:8px}.action-menu-popup{box-sizing:border-box;min-width:0;overflow:auto;overscroll-behavior:contain}.action-menu-popup button{min-height:32px;white-space:normal}.action-menu-popup button:disabled{opacity:.45;cursor:default}.action-menu-popup button:disabled:hover{background:transparent}.action-menu-popup button .ic{flex:none}.action-menu-check{margin-left:auto;color:var(--accent)}.action-menu-footer{border-top:1px solid var(--line);padding:6px 2px 2px;margin-top:3px}
</style>

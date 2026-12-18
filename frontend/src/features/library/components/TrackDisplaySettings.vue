<script setup>
import {ref,computed,nextTick,onBeforeUnmount,watch,useId} from 'vue'
import {SlidersHorizontal,Table,List} from 'lucide-vue-next'
import UiCheckbox from '../../../shared/ui/UiCheckbox.vue'
import {listenForMenuDismiss} from '../../../shared/ui/dismiss-menu.js'
import {TRACK_TABLE_COLUMNS,useTrackDisplayPreferences} from '../track-display.js'

const props=defineProps({scope:{type:String,default:'library'}})
const id=useId(),trigger=ref(null),popup=ref(null),opened=ref(false),position=ref({})
const display=useTrackDisplayPreferences(props.scope)
const customized=computed(()=>display.columns.value.length!==TRACK_TABLE_COLUMNS.length)
const active=computed(()=>customized.value||props.scope==='album'&&display.view.value==='list')
let stopDismiss
function place(){
 if(!trigger.value)return
 const r=trigger.value.getBoundingClientRect(),w=document.documentElement.clientWidth,h=window.innerHeight,width=Math.min(252,w-16)
 const below=h-r.bottom-12,above=r.top-12,needed=Math.min(360,popup.value?.scrollHeight||260),up=below<needed&&above>below
 position.value={left:Math.max(8,Math.min(r.right-width,w-width-8))+'px',width:width+'px',maxHeight:Math.max(96,up?above:below)+'px',...(up?{bottom:h-r.top+5+'px'}:{top:r.bottom+5+'px'})}
}
function outside(event){if(!trigger.value?.contains(event.target)&&!popup.value?.contains(event.target))close(false)}
function scrolled(event){if(!popup.value?.contains(event.target))place()}
function close(restore=true){if(!opened.value)return;opened.value=false;stopDismiss?.();stopDismiss=null;window.removeEventListener('resize',place);window.removeEventListener('scroll',scrolled,true);if(restore)nextTick(()=>trigger.value?.focus({preventScroll:true}))}
async function open(){if(opened.value)return;place();opened.value=true;stopDismiss=listenForMenuDismiss({outside,escape:event=>{event.preventDefault();close()}});window.addEventListener('resize',place);window.addEventListener('scroll',scrolled,true);await nextTick();if(opened.value){place();popup.value?.querySelector('button:not(:disabled),input:not(:disabled)')?.focus({preventScroll:true})}}
function setColumn(id,enabled){const next=enabled?[...display.columns.value,id]:display.columns.value.filter(value=>value!==id);display.setColumns(next)}
function restoreColumns(){display.resetColumns()}
function key(event){if(event.key==='Tab'){close(false);trigger.value?.focus({preventScroll:true})}}
watch(()=>props.scope,()=>close(false))
onBeforeUnmount(()=>close(false))
</script>
<template>
 <button ref="trigger" type="button" class="track-filter-trigger track-display-trigger" :class="{filtered:active,'is-open':opened}" aria-label="显示设置" title="显示设置" aria-haspopup="dialog" :aria-expanded="opened" :aria-controls="opened?id:undefined" @click="opened?close():open()" @keydown.down.prevent="open()" @keydown.up.prevent="open()">
  <SlidersHorizontal class="ic"/><span v-if="active" class="track-filter-dot" aria-hidden="true"/>
 </button>
 <Teleport to="body">
  <div v-if="opened" :id="id" ref="popup" class="track-filter-popup track-display-popup" :style="position" role="dialog" aria-label="显示设置" @keydown="key">
   <section v-if="props.scope==='album'" class="track-display-section">
    <div class="track-display-heading">显示方式</div>
    <div class="track-display-modes" role="radiogroup" aria-label="专辑曲目显示方式">
     <button type="button" role="radio" :aria-checked="display.view.value==='table'" :class="{selected:display.view.value==='table'}" @click="display.setView('table')"><Table class="ic"/>表格</button>
     <button type="button" role="radio" :aria-checked="display.view.value==='list'" :class="{selected:display.view.value==='list'}" @click="display.setView('list')"><List class="ic"/>列表</button>
    </div>
   </section>
   <section v-if="props.scope!=='album'||display.view.value==='table'" class="track-display-section">
    <div class="track-display-column-heading"><span class="track-display-heading">表格列</span><button type="button" :disabled="!customized" @click="restoreColumns">恢复默认</button></div>
    <div class="track-display-columns">
     <UiCheckbox v-for="column in TRACK_TABLE_COLUMNS" :key="column.id" :model-value="display.columns.value.includes(column.id)" :aria-label="'显示'+column.label" @update:model-value="setColumn(column.id,$event)">{{column.label}}</UiCheckbox>
    </div>
   </section>
   <p v-else class="track-display-fixed-note">列表模式使用固定布局</p>
  </div>
 </Teleport>
</template>

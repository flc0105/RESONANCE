<script setup>
import {computed,ref} from 'vue'
import {Globe,LocateFixed,Minus,Plus} from 'lucide-vue-next'
import IconButton from './IconButton.vue'
import UiActionMenu from './ui/UiActionMenu.vue'
import OnlineLyricsDialog from './OnlineLyricsDialog.vue'
import {getWorkspace} from '../workspace'
const props=defineProps({track:{type:Object,required:true},floating:Boolean,follow:Boolean,items:{type:Array,required:true},offset:{type:Number,required:true},offsetDisabled:Boolean})
const emit=defineEmits(['apply','toggle-follow','select','adjust-offset'])
const online=getWorkspace().online,searchDialog=ref(null)
const menuItems=computed(()=>props.floating?[
  ...(online?[{key:'search',label:'在线搜索',icon:Globe}]:[]),
  {key:'follow',label:'跟随',icon:LocateFixed,checked:props.follow},...props.items
]:props.items)
function select(key){
  if(key==='search'){if(online)searchDialog.value?.start()}
  else if(key==='follow')emit('toggle-follow')
  else emit('select',key)
}
</script>
<template>
  <div class="lyric-toolbar" :class="{floating}">
    <OnlineLyricsDialog ref="searchDialog" :key="track.id" :track="track" :hide-trigger="floating" @apply="emit('apply',$event)"/>
    <IconButton v-if="!floating" class="lyric-follow" :icon="LocateFixed" :active="follow" :aria-pressed="follow" :label="follow?'暂停跟随':'恢复跟随'" @click="emit('toggle-follow')"/>
    <UiActionMenu :key="track.id" :items="menuItems" label="歌词工具" @select="select">
      <template #footer><div class="lyric-menu-offset" role="group" aria-label="歌词时间偏移"><IconButton :icon="Minus" role="menuitem" label="延迟 0.25 秒" :disabled="offsetDisabled" @click="emit('adjust-offset',-.25)"/><output aria-label="当前歌词偏移" :title="'歌词偏移 '+offset.toFixed(2)+' 秒'">{{offset>0?'+':''}}{{offset.toFixed(2)}} s</output><IconButton :icon="Plus" role="menuitem" label="提前 0.25 秒" :disabled="offsetDisabled" @click="emit('adjust-offset',.25)"/></div></template>
    </UiActionMenu>
  </div>
</template>
<style scoped>
.lyric-toolbar{display:flex;align-items:center;gap:8px;justify-self:end;flex:none}
.lyric-follow,.lyric-toolbar:not(.floating) :deep(.action-menu-anchor>.icon-btn){width:34px;height:34px;border-radius:7px}
.lyric-toolbar:not(.floating) :deep(.action-menu-anchor>.icon-btn){border:1px solid var(--line2)}
.lyric-follow.active{color:var(--accent);background:var(--surface2)}
.lyric-menu-offset{display:flex;align-items:center;justify-content:space-between;gap:4px;min-width:0}
.lyric-menu-offset output{font-size:12px;font-variant-numeric:tabular-nums;white-space:nowrap}
.lyric-menu-offset .icon-btn{flex:none;justify-content:center;min-width:32px;padding:5px}
@media(max-width:740px){
 .lyric-toolbar.floating{position:absolute;right:10px;bottom:10px;z-index:2}
 .lyric-toolbar.floating :deep(.action-menu-anchor>.icon-btn){width:44px;height:44px;border:1px solid rgba(255,255,255,.20);border-radius:50%;background-color:rgba(255,255,255,.10);background-image:linear-gradient(145deg,rgba(255,255,255,.15),transparent 70%);color:var(--text);-webkit-backdrop-filter:blur(14px) saturate(150%);backdrop-filter:blur(14px) saturate(150%);box-shadow:0 3px 12px #0002,inset 0 1px 0 #ffffff22}
 html[data-theme="light"] .lyric-toolbar.floating :deep(.action-menu-anchor>.icon-btn){background-color:rgba(255,255,255,.28);border-color:rgba(70,78,90,.20);box-shadow:0 3px 12px #0001,inset 0 1px 0 #ffffff88}
 .lyric-toolbar.floating :deep(.action-menu-anchor>.icon-btn.active){color:var(--accent);border-color:var(--accent)}
}
</style>

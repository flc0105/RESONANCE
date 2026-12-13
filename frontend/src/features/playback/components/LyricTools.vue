<script setup>
import {computed,watch,onBeforeUnmount} from 'vue'
import {Globe,LocateFixed,Minus,Plus,Puzzle} from 'lucide-vue-next'
import IconButton from '../../../shared/ui/IconButton.vue'
import UiActionMenu from '../../../shared/ui/UiActionMenu.vue'
import {useExtensions} from '../../../extensions/host.js'
import {Mount} from '../../../extensions/extension-contracts.js'
const props=defineProps({track:{type:Object,required:true},floating:Boolean,follow:Boolean,items:{type:Array,required:true},offset:{type:Number,required:true},offsetDisabled:Boolean})
const emit=defineEmits(['apply','toggle-follow','select','adjust-offset'])
const extensions=useExtensions()
const icons={globe:Globe}
const lyricExtensions=computed(()=>extensions.actions(Mount.LYRICS_ACTIONS).map(action=>({...action,icon:icons[action.icon]||Puzzle})))
let ownedContext=null
function closeOwned(){
  if(ownedContext&&extensions.active.value?.context===ownedContext)extensions.close()
  ownedContext=null
}
function openAction(action){
  const context={trackId:props.track.id,artist:props.track.artist,title:props.track.title}
  ownedContext=context
  extensions.open(action,context,data=>{
    if(ownedContext!==context)return
    ownedContext=null
    if(props.track.id===context.trackId)emit('apply',data,action.extensionId)
  },()=>{if(ownedContext===context)ownedContext=null})
}
watch(()=>props.track.id,closeOwned,{flush:'sync'})
onBeforeUnmount(closeOwned)
const favorite=computed(()=>props.items.find(item=>item.key==='favorite'))
const otherItems=computed(()=>props.items.filter(item=>item.key!=='favorite'))
const menuItems=computed(()=>props.floating?[
  ...lyricExtensions.value,
  {key:'follow',label:'跟随',icon:LocateFixed,checked:props.follow},...otherItems.value
]:otherItems.value)
function select(key){
  const action=lyricExtensions.value.find(item=>item.key===key)
  if(action)openAction(action)
  else if(key==='follow')emit('toggle-follow')
  else emit('select',key)
}
</script>
<template>
  <div class="lyric-toolbar" :class="{floating}">
    <template v-if="!floating"><button v-for="action in lyricExtensions" :key="action.key" type="button" class="btn lyric-extension-trigger" :aria-label="action.accessibleLabel||action.label" :title="action.accessibleLabel||action.label" @click="openAction(action)"><component :is="action.icon" class="ic"/><span>{{action.label}}</span></button></template>
    <IconButton v-if="!floating" class="lyric-follow" :icon="LocateFixed" :active="follow" :aria-pressed="follow" :label="follow?'暂停跟随':'恢复跟随'" @click="emit('toggle-follow')"/>
    <IconButton v-if="favorite" class="lyric-favorite" :class="{liked:favorite.checked}" :icon="favorite.icon" :label="favorite.label" :aria-pressed="favorite.checked" :disabled="favorite.disabled" @click="select(favorite.key)"/>
    <UiActionMenu :key="track.id" :items="menuItems" label="歌词工具" @select="select">
      <template #footer><div class="lyric-menu-offset" role="group" aria-label="歌词时间偏移"><IconButton :icon="Minus" role="menuitem" label="延迟 0.25 秒" :disabled="offsetDisabled" @click="emit('adjust-offset',-.25)"/><output aria-label="当前歌词偏移" :title="'歌词偏移 '+offset.toFixed(2)+' 秒'">{{offset>0?'+':''}}{{offset.toFixed(2)}} s</output><IconButton :icon="Plus" role="menuitem" label="提前 0.25 秒" :disabled="offsetDisabled" @click="emit('adjust-offset',.25)"/></div></template>
    </UiActionMenu>
  </div>
</template>
<style scoped>
.lyric-toolbar{display:flex;align-items:center;gap:8px;justify-self:end;flex:none}
.lyric-extension-trigger{white-space:nowrap;flex:none}
@media(max-width:540px){.lyric-extension-trigger{font-size:11px}}
.lyric-follow,.lyric-favorite,.lyric-toolbar:not(.floating) :deep(.action-menu-anchor>.icon-btn){width:34px;height:34px;border-radius:7px}
.lyric-toolbar:not(.floating) :deep(.action-menu-anchor>.icon-btn){border:1px solid var(--line2)}
.lyric-follow,.lyric-favorite,.lyric-extension-trigger{border:1px solid var(--media-glass-border);background:var(--media-glass-bg);-webkit-backdrop-filter:var(--media-glass-filter);backdrop-filter:var(--media-glass-filter);box-shadow:none}
.lyric-follow.active{color:var(--accent);background:color-mix(in srgb,var(--surface2) 38%,transparent)}
.lyric-favorite.liked{color:var(--accent)}.lyric-favorite.liked :deep(.ic){fill:currentColor}
.lyric-menu-offset{display:flex;align-items:center;justify-content:space-between;gap:4px;min-width:0}
.lyric-menu-offset output{font-size:12px;font-variant-numeric:tabular-nums;white-space:nowrap}
.lyric-menu-offset .icon-btn{flex:none;justify-content:center;min-width:32px;padding:5px}
@media(max-width:740px){
 .lyric-toolbar.floating{position:absolute;right:10px;bottom:10px;z-index:2}
 .lyric-toolbar.floating .lyric-favorite,.lyric-toolbar.floating :deep(.action-menu-anchor>.icon-btn){width:44px;height:44px;border:1px solid var(--media-glass-border);border-radius:14px;background:var(--media-glass-bg);color:var(--text);-webkit-backdrop-filter:var(--media-glass-filter);backdrop-filter:var(--media-glass-filter);box-shadow:none}
 .lyric-toolbar.floating .lyric-favorite.liked{color:var(--accent)}
 .lyric-toolbar.floating :deep(.action-menu-anchor>.icon-btn.active){color:var(--accent);border-color:var(--accent)}
}
</style>

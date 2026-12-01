<script setup>
import {computed} from 'vue'
import {Play,Pause,SkipBack,SkipForward,Shuffle,Repeat,Repeat1,ListOrdered} from 'lucide-vue-next'
import {usePlayer} from '../stores/player'
import IconButton from './IconButton.vue'
import UiActionMenu from './ui/UiActionMenu.vue'
const p=usePlayer();defineProps({large:Boolean})
const modeIcon=computed(()=>p.repeat==='one'?Repeat1:p.shuffle?Shuffle:p.repeat==='all'?Repeat:ListOrdered)
const modes=computed(()=>[
  {key:'order',label:'顺序播放',icon:ListOrdered,checked:!p.shuffle&&p.repeat==='off'},
  {key:'shuffle',label:'随机播放',icon:Shuffle,checked:p.shuffle},
  {key:'all',label:'列表循环',icon:Repeat,checked:p.repeat==='all'},
  {key:'one',label:'单曲循环',icon:Repeat1,checked:p.repeat==='one'}
])
function setRepeat(value){for(let i=0;i<2&&p.repeat!==value;i++)p.cycleRepeat()}
function selectMode(key){
  if(key==='order'){if(p.shuffle)p.toggleShuffle();setRepeat('off')}
  else if(key==='shuffle')p.toggleShuffle()
  else if(key==='all'||key==='one')setRepeat(p.repeat===key?'off':key)
}
</script>
<template><div :class="large?'now-buttons':'player-controls'"><div v-if="large" class="cover-leading"><slot name="leading"/></div><IconButton v-else :icon="Shuffle" label="随机播放" :active="p.shuffle" @click="p.toggleShuffle()"/><IconButton :icon="SkipBack" label="上一首" :disabled="!p.current" @click="p.prev()"/><button class="play-circle" :class="{'big-play':large}" :aria-label="p.playing?'暂停':'播放'" :disabled="!p.current&&!p.queue.length" @click="p.current?p.toggle():p.next()"><component :is="p.playing?Pause:Play" class="ic" :fill="'currentColor'"/></button><IconButton :icon="SkipForward" label="下一首" :disabled="!p.queue.length" @click="p.next()"/><UiActionMenu v-if="large" :icon="modeIcon" :active="p.shuffle||p.repeat!=='off'" :items="modes" label="播放模式" @select="selectMode"/><IconButton v-else :icon="p.repeat==='one'?Repeat1:Repeat" :label="'循环：'+p.repeat" :active="p.repeat!=='off'" @click="p.cycleRepeat()"/></div></template>

<style scoped>
.cover-leading,.now-buttons>.action-menu-anchor{display:inline-flex;align-items:center;justify-content:center;flex:none;width:32px}
@media(max-width:360px){.now-buttons{gap:clamp(10px,5vw,18px)}}
</style>

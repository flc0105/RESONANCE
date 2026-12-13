<script setup>
import {Play,Pause,SkipBack,SkipForward,Shuffle,Repeat,Repeat1} from 'lucide-vue-next'
import {usePlayer} from '../player'
import IconButton from '../../../shared/ui/IconButton.vue'
const p=usePlayer();defineProps({large:Boolean})
</script>
<template><div :class="large?'now-buttons':'player-controls'"><IconButton :icon="Shuffle" label="随机播放" :active="p.shuffle" @click="p.toggleShuffle()"/><IconButton :icon="SkipBack" label="上一首" :disabled="!p.current" @click="p.prev()"/><button class="play-circle" :class="{'big-play':large}" :aria-label="p.playing?'暂停':'播放'" :disabled="!p.current&&!p.queue.length" @click="p.current?p.toggle():p.next()"><component :is="p.playing?Pause:Play" class="ic" :fill="'currentColor'"/></button><IconButton :icon="SkipForward" label="下一首" :disabled="!p.queue.length" @click="p.next()"/><IconButton :icon="p.repeat==='one'?Repeat1:Repeat" :label="'循环：'+p.repeat" :active="p.repeat!=='off'" @click="p.cycleRepeat()"/></div></template>

<style scoped>
@media(max-width:360px){.now-buttons{gap:clamp(10px,5vw,18px)}}
</style>

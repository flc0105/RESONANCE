<script setup>
import {usePlayer} from '../stores/player';import {time} from '../api'
const p=usePlayer();defineProps({large:Boolean})
</script>
<template><div :class="large?'now-progress':'player-timeline'"><span>{{time(p.position)}}</span><input class="range" type="range" aria-label="播放进度" min="0" :max="p.duration||1" step="0.1" :value="p.position" :disabled="!p.current" :style="{'--fill':(p.duration?p.position/p.duration*100:0)+'%'}" @input="p.seek($event.target.value)"><span>{{time(p.duration)}}</span></div></template>

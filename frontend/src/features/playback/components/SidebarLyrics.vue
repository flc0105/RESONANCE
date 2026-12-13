<script setup>
import {MicVocal} from 'lucide-vue-next'
import SyncedLyricLines from './SyncedLyricLines.vue'
defineProps({target:[String,Number],lines:{type:Array,default:()=>[]},active:{type:Number,default:-1},follow:Boolean})
const emit=defineEmits(['update:follow','seek'])
</script>
<template>
  <section class="sidebar-lyrics" aria-label="同步歌词">
    <SyncedLyricLines v-if="lines.length" compact :key="target" :lines="lines" :active="active" :follow="follow" translation seekable @update:follow="emit('update:follow',$event)" @seek="emit('seek',$event)"/>
    <div v-else class="right-empty-state muted small"><MicVocal class="ic" aria-hidden="true"/><p>{{target?'暂无同步歌词':'选择音乐开始播放'}}</p></div>
  </section>
</template>
<style scoped>
.sidebar-lyrics{flex:1;min-width:0;min-height:0;display:flex;flex-direction:column;overflow:hidden}
</style>

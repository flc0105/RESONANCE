<script setup>
import {computed,watch} from 'vue'
import {getWorkspace} from '../workspace'
import {usePlayer} from '../stores/player'
import {api} from '../api'
import {useSyncedLyrics} from '../synced-lyrics'
import SyncedLyricLines from './SyncedLyricLines.vue'
const p=usePlayer(),workspace=getWorkspace()
// This view is mounted only while lyrics are selected in the visible desktop sidebar.
const target=computed(()=>p.current?.id||null)
const isCurrent=computed(()=>Boolean(target.value))
const {lyrics,follow,active,resetLyrics,loadLyrics,seekLine}=useSyncedLyrics({target,isCurrent,player:p,workspace,api})
watch(target,async id=>{
  resetLyrics()
  if(!id)return
  try{await loadLyrics(id)}catch{/* The full lyrics view retains its existing error feedback. */}
},{immediate:true})
const hasLines=computed(()=>Boolean(lyrics.value.lines?.length))
function toggleFollow(){follow.value=!follow.value}
defineExpose({hasLines,follow,toggleFollow})
</script>
<template>
  <section class="sidebar-lyrics" aria-label="同步歌词">
    <SyncedLyricLines v-if="hasLines" compact :key="target" :lines="lyrics.lines" :active="active" v-model:follow="follow" translation seekable @seek="seekLine"/>
    <p v-else class="muted small sidebar-lyrics-empty">{{target?'暂无同步歌词':'选择音乐开始播放'}}</p>
  </section>
</template>
<style scoped>
.sidebar-lyrics{flex:1;min-width:0;min-height:0;display:flex;flex-direction:column;overflow:hidden}
.sidebar-lyrics-empty{padding:8px 0}
</style>

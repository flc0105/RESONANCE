<script setup>
import {computed,watch} from 'vue'
import {ChevronDown,ChevronRight,LocateFixed} from 'lucide-vue-next'
import {getWorkspace} from '../workspace'
import {usePlayer} from '../stores/player'
import {api} from '../api'
import {useSyncedLyrics} from '../synced-lyrics'
import IconButton from './IconButton.vue'
import SyncedLyricLines from './SyncedLyricLines.vue'
const props=defineProps({expanded:Boolean})
const emit=defineEmits(['update:expanded'])
const p=usePlayer(),workspace=getWorkspace()
// A collapsed panel has no lyric target and therefore no position dependency or resource read.
const target=computed(()=>props.expanded?p.current?.id:null)
const isCurrent=computed(()=>Boolean(target.value))
const {lyrics,follow,active,resetLyrics,loadLyrics,seekLine}=useSyncedLyrics({target,isCurrent,player:p,workspace,api})
watch(target,async id=>{
  resetLyrics()
  if(!id)return
  try{await loadLyrics(id)}catch{/* The full lyrics view retains its existing error feedback. */}
},{immediate:true})
const hasLines=computed(()=>props.expanded&&Boolean(lyrics.value.lines?.length))
</script>
<template>
  <section class="sidebar-lyrics" :class="{'is-collapsed':!expanded}" aria-label="同步歌词">
    <div class="sidebar-lyrics-head">
      <button type="button" class="sidebar-lyrics-toggle" :aria-expanded="expanded" @click="emit('update:expanded',!expanded)"><span>SYNCED LYRICS</span><component :is="expanded?ChevronDown:ChevronRight" class="ic"/></button>
      <IconButton v-if="hasLines" class="sidebar-lyrics-follow" :icon="LocateFixed" :active="follow" :aria-pressed="follow" :label="follow?'暂停跟随':'恢复跟随'" @click="follow=!follow"/>
    </div>
    <SyncedLyricLines v-if="hasLines" compact :key="target" :lines="lyrics.lines" :active="active" v-model:follow="follow" translation seekable @seek="seekLine"/>
  </section>
</template>
<style scoped>
.sidebar-lyrics{margin-top:13px;min-width:0}
.sidebar-lyrics-head{display:flex;align-items:center;gap:6px;min-height:28px}
.sidebar-lyrics-toggle{display:flex;align-items:center;justify-content:space-between;gap:7px;flex:1;min-width:0;padding:5px 0;border:0;background:transparent;color:var(--muted);cursor:pointer;font-size:10px;font-weight:700;letter-spacing:.13em;text-align:left}
.sidebar-lyrics-toggle .ic{width:15px;height:15px}
.sidebar-lyrics-toggle:hover{color:var(--text)}
.sidebar-lyrics-follow.icon-btn{width:26px;height:26px;padding:4px;flex:none;border-radius:5px}
.sidebar-lyrics-follow :deep(.ic){width:15px;height:15px}
.sidebar-lyrics-follow.active{color:var(--accent)}
.sidebar-lyrics .compact-lyrics{margin-top:5px}
</style>

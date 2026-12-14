<script setup>
import {useRoute} from 'vue-router'
import {AudioLines,ArrowUpRight,ChevronRight,MicVocal,ListMusic,LocateFixed} from 'lucide-vue-next'
import {replacePlaybackLink} from '../../features/playback/playback-context'
import {streamLabel} from '../../features/playback/stream-quality'
import ArtistCredit from '../../features/library/components/ArtistCredit.vue'
import Cover from '../../features/library/components/Cover.vue'
import IconButton from '../../shared/ui/IconButton.vue'
import SidebarLyrics from '../../features/playback/components/SidebarLyrics.vue'
import QueueSummary from '../../features/playback/components/QueueSummary.vue'
const props=defineProps({p:{type:Object,required:true},pane:{type:Object,required:true},lyrics:{type:Object,required:true}})
const r=useRoute()
const {rightPane,paneHeight,compactAt,startPaneResize,movePaneResize,stopPaneResize,keyPaneResize,sidebarView}=props.pane
const {sidebarTarget,sidebarLyricData,sidebarFollow,sidebarActive,sidebarSeekLine,sidebarHasLines,sidebarBothEmpty}=props.lyrics
</script>
<template><aside class="rightbar" ref="rightPane" :class="{'both-empty':sidebarBothEmpty,'resized-identity':paneHeight!==null,'compact-identity':paneHeight!==null&&paneHeight<=compactAt}" :style="{'--right-identity-height':paneHeight===null?null:paneHeight+'px','--right-identity-overhead':(compactAt-70)+'px'}">
  <div class="right-title"><span>NOW PLAYING</span><RouterLink aria-label="展开" to="/now-playing" :replace="replacePlaybackLink(r,'/now-playing')"><ArrowUpRight class="ic"/></RouterLink></div>
  <div class="right-identity">
    <RouterLink class="right-cover" to="/now-playing" :replace="replacePlaybackLink(r,'/now-playing')"><Cover :cover="p.current?.cover"/></RouterLink>
    <div class="right-song"><div><h2 :title="p.current?.title">{{p.current?.title||'未选择曲目'}}</h2><p :title="p.current?.artist"><ArtistCredit v-if="p.current?.artist" :track="p.current" live/><template v-else>选择音乐开始播放</template></p></div></div>
  </div>
  <div class="right-pane-splitter" role="separator" tabindex="0" aria-label="调整播放侧栏上下空间" aria-orientation="horizontal" @pointerdown="startPaneResize" @pointermove="movePaneResize" @pointerup="stopPaneResize" @pointercancel="stopPaneResize" @lostpointercapture="stopPaneResize" @keydown="keyPaneResize" @dblclick="paneHeight=null"></div>
  <div class="right-lower">
    <RouterLink v-if="sidebarBothEmpty" class="right-quality" to="/signal" :replace="replacePlaybackLink(r,'/signal')"><span class="quality-icon"><AudioLines class="ic"/></span><div><strong>{{p.playbackTarget==='native'?'Native':p.preparation||(p.resource?.transport==='temporary'?'Playback Cache':p.resource?.mode==='transcoded'?'Transcoded · Cached':p.resource?.reason||'未播放')}}</strong><small>{{p.playbackTarget==='native'?(p.native?.runtime?.hardware?.rate?p.native.runtime.hardware.rate/1000+' kHz':'—'):streamLabel(p.resource?.stream)}}</small></div><ChevronRight class="ic"/></RouterLink>
    <div class="right-title queue-head right-view-head">
      <span>{{sidebarView==='lyrics'?'SYNCED LYRICS':'UP NEXT'}}</span>
      <div class="right-view-actions">
        <RouterLink v-if="sidebarView==='queue'" to="/queue">全部 <ChevronRight class="ic"/></RouterLink>
        <IconButton v-if="sidebarView==='lyrics'&&sidebarHasLines" :icon="LocateFixed" :active="sidebarFollow" :aria-pressed="sidebarFollow" :label="sidebarFollow?'暂停跟随':'恢复跟随'" @click="sidebarFollow=!sidebarFollow"/>
        <div class="right-view-switch" role="group" aria-label="右侧播放视图">
          <IconButton :icon="ListMusic" label="播放队列" :active="sidebarView==='queue'" :aria-pressed="sidebarView==='queue'" @click="sidebarView='queue'"/>
          <IconButton :icon="MicVocal" label="同步歌词" :active="sidebarView==='lyrics'" :aria-pressed="sidebarView==='lyrics'" @click="sidebarView='lyrics'"/>
        </div>
      </div>
    </div>
    <SidebarLyrics v-if="sidebarView==='lyrics'" :target="sidebarTarget" :lines="sidebarLyricData.lines" :active="sidebarActive" v-model:follow="sidebarFollow" @seek="sidebarSeekLine"/>
    <div v-else class="right-queue-scroll" aria-label="播放队列">
      <div v-for="(t,i) in p.upNext" :key="i" class="mini-track plain-button" @click="p.playQueueItem(p.upNextIndices[i])"><Cover class="tiny" :cover="t.cover"/><div><button type="button" class="artist-credit-title" @click.stop="p.playQueueItem(p.upNextIndices[i])"><strong>{{t.title}}</strong></button><small><ArtistCredit :track="t" live/></small></div></div>
      <QueueSummary :remaining="p.upNextIndices.length-p.upNext.length" :total="p.rollingSelection?p.rollingTotal:null"/>
      <div v-if="!p.upNext.length" class="right-empty-state muted small"><ListMusic class="ic" aria-hidden="true"/><p>播放队列为空</p></div>
    </div>
  </div>
</aside></template>

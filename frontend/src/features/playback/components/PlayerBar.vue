<script setup>
import ArtistCredit from '../../library/components/ArtistCredit.vue'
import {Play,Pause,SkipForward,AudioLines,ListMusic,MicVocal,Volume2} from 'lucide-vue-next'
import {usePlayer} from '../player';import QualitySelector from './QualitySelector.vue';import {quality} from '../../../shared/format/media.js';import Cover from '../../library/components/Cover.vue';import PlayerControls from './PlayerControls.vue';import SeekBar from './SeekBar.vue';import IconButton from '../../../shared/ui/IconButton.vue'
import {useRoute} from 'vue-router'
import {getWorkspace} from '../../../app/workspace.js'
import PlaybackOutputMenu from './PlaybackOutputMenu.vue'
import {replacePlaybackLink} from '../playback-context'
const p=usePlayer(),r=useRoute(),online=getWorkspace().online
</script>
<template><footer class="player"><RouterLink to="/now-playing" :replace="replacePlaybackLink(r,'/now-playing')" custom v-slot="{href,navigate}"><div class="player-track" @click="navigate"><a :href="href" class="player-cover-link" tabindex="-1" aria-label="正在播放" @click.stop="navigate"><Cover class="player-art" :cover="p.current?.cover"/></a><div><a :href="href" @click.stop="navigate"><strong>{{p.current?.title||'未选择曲目'}}</strong></a><span><ArtistCredit v-if="!p.presentation.preparation&&p.current?.artist" :track="p.current" live/><template v-else>{{p.presentation.preparation||'Personal Music Library'}}</template></span></div></div></RouterLink><div class="player-center"><PlayerControls/><SeekBar/></div><div class="player-end"><RouterLink class="audio-chip" to="/signal" :replace="replacePlaybackLink(r,'/signal')"><AudioLines class="ic"/><span>{{p.output.label}}{{p.output.status==='Exclusive'?' · Exclusive':''}}</span></RouterLink><QualitySelector v-if="p.qualityControl" compact/><div class="player-end-actions"><PlaybackOutputMenu v-if="online"/><RouterLink aria-label="歌词" to="/lyrics" :replace="replacePlaybackLink(r,'/lyrics')"><MicVocal class="ic"/></RouterLink><RouterLink aria-label="队列" to="/queue"><ListMusic class="ic"/></RouterLink></div><div class="volume"><Volume2 class="ic"/><input type="range" class="range" min="0" max="1" step=".01" :value="p.volume" aria-label="音量" :style="{'--fill':p.volume*100+'%'}" @input="p.volumeInput($event.target.value)" @change="p.volumeCommit($event.target.value)"></div></div><div class="mobile-player-controls"><IconButton :icon="p.playing?Pause:Play" label="播放 / 暂停" :disabled="!p.current&&!p.queue.length" @click="p.current?p.toggle():p.next()"/><IconButton :icon="SkipForward" label="下一首" :disabled="!p.queue.length" @click="p.next()"/><PlaybackOutputMenu v-if="online"/></div><div class="mobile-progress"><i :style="{width:(p.duration?p.position/p.duration*100:0)+'%'}"/></div></footer></template>

<style scoped>
.player-end .audio-chip{box-sizing:border-box;height:26px;padding:5px 7px;display:inline-flex;align-items:center;font-size:10px;line-height:14px;border-radius:5px}
.player-end-actions{display:inline-flex;align-items:center;gap:11.9px;flex:none}
@media(max-width:980px){.player-end-actions{gap:9.35px}}
@media(min-width:1151px){.player-end-actions{gap:7.65px}}
.player-end-actions>a[aria-label],.player-end-actions :deep(.output-menu-trigger){display:inline-flex;align-items:center;justify-content:center;width:27px;height:27px;padding:0;flex:none;border-radius:6px;color:var(--muted)}
.player-end-actions>a[aria-label]:hover,.player-end-actions :deep(.output-menu-trigger:hover){color:var(--text);background:var(--surface2)}
.player-end-actions :deep(.output-menu-trigger.active){color:var(--accent)}
.player-end-actions>a[aria-label] .ic,.player-end-actions :deep(.output-menu-trigger .ic){width:18px;height:18px;flex:none;stroke-width:2}
@media(max-width:740px){.mobile-player-controls{gap:12px}}
</style>

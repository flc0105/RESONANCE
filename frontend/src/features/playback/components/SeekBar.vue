<script setup>
import {computed,ref,onMounted,onBeforeUnmount} from 'vue'
import {usePlayer} from '../player';import {time} from '../../../shared/format/media.js'
import {getWorkspace} from '../../../app/workspace'
import {seekBarStyle,useWaveform,waveformPath,compactWaveformPath} from '../waveform'
const p=usePlayer(),props=defineProps({large:Boolean})
const wanted=computed(()=>seekBarStyle.value==='waveform'&&getWorkspace().online?p.current?.id||null:null)
const waveform=useWaveform(wanted)
const track=ref(null),artWidth=ref(0)
let observer
onMounted(()=>{
  if(props.large)return
  const measure=()=>{artWidth.value=Math.max(0,track.value.clientWidth-16)}
  measure()
  if(typeof ResizeObserver!=='undefined'){
    observer=new ResizeObserver(measure);observer.observe(track.value)
  }
})
onBeforeUnmount(()=>observer?.disconnect())
const path=computed(()=>{
  if(!wanted.value||waveform.value?.id!==wanted.value)return ''
  const levels=waveform.value.levels
  return props.large?waveformPath(levels,96):compactWaveformPath(levels,artWidth.value)
})
function commitSeek(event){if(p.seekCommit(event.target.value)===false)event.target.value=p.position}
const fill=computed(()=>(p.duration?Math.min(100,Math.max(0,p.position/p.duration*100)):0)+'%')
</script>
<template>
  <div :class="large?'now-progress':'player-timeline'">
    <span>{{time(p.position)}}</span>
    <div ref="track" class="seek-track" :class="{'wave-seek':path,'wave-seek-large':path&&large}" :style="{'--fill':fill}">
      <div v-if="path" class="wave-seek-art" aria-hidden="true">
        <svg viewBox="0 0 1000 32" preserveAspectRatio="none"><path :d="path"/></svg>
        <svg class="wave-seek-played" viewBox="0 0 1000 32" preserveAspectRatio="none"><path :d="path"/></svg>
        <i class="wave-seek-head"/>
      </div>
      <input class="range" :class="{'wave-seek-input':path}" type="range" aria-label="播放进度" min="0" :max="p.duration||1" step="0.1" :value="p.position" :disabled="!p.current" @input="p.seekInput($event.target.value)" @change="commitSeek">
    </div>
    <span>{{time(p.duration)}}</span>
  </div>
</template>
<style scoped>
.seek-track{display:flex;flex:1;min-width:0}
.wave-seek{position:relative;height:28px;isolation:isolate;border-radius:4px}
.wave-seek-large{height:60px}
.wave-seek-art{position:absolute;inset:1px 8px;pointer-events:none}
.wave-seek-art svg{position:absolute;inset:0;width:100%;height:100%;fill:var(--muted);opacity:.50}
.wave-seek-art .wave-seek-played{fill:var(--accent);opacity:1;clip-path:inset(0 calc(100% - var(--fill)) 0 0)}
.wave-seek-head{position:absolute;left:var(--fill);top:0;bottom:0;width:1px;transform:translateX(-50%);background:var(--accent);border-radius:2px}
.wave-seek .wave-seek-input{position:absolute;inset:0;display:block;width:100%;height:100%;margin:0;background:transparent;opacity:0;cursor:pointer}
.wave-seek:focus-within{outline:2px solid var(--accent);outline-offset:2px}
</style>

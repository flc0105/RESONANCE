<script setup>
import {ref,watch,nextTick,onMounted,onBeforeUnmount} from 'vue'
import {scrollActiveLyric} from '../synced-lyrics'
const props=defineProps({lines:{type:Array,default:()=>[]},active:{type:Number,default:-1},follow:Boolean,translation:Boolean,seekable:Boolean,mobile:Boolean,compact:Boolean,emptyText:String})
const emit=defineEmits(['update:follow','seek'])
const scroller=ref(null)
function scroll(){scrollActiveLyric(scroller.value,props.follow,props.active,props.compact)}
function resetScroll(){if(scroller.value)scroller.value.scrollTop=0}
function pauseFollow(){emit('update:follow',false)}
watch(()=>[props.active,props.follow,props.lines],()=>nextTick(scroll),{immediate:true})
watch(()=>props.translation,()=>{if(props.mobile||props.compact)nextTick(scroll)})
// The sidebar viewport changes with window height; re-center only while following.
let resizeObserver
onMounted(()=>{
  if(props.compact&&scroller.value&&typeof ResizeObserver!=='undefined'){
    resizeObserver=new ResizeObserver(()=>nextTick(scroll))
    resizeObserver.observe(scroller.value)
  }
})
onBeforeUnmount(()=>resizeObserver?.disconnect())
defineExpose({scroll,resetScroll})
</script>
<template>
  <div ref="scroller" class="lyric-lines live-lyrics" :class="{'compact-lyrics':compact}" @wheel.passive="pauseFollow" @touchstart.passive="!mobile&&pauseFollow()" @touchmove.passive="mobile&&pauseFollow()">
    <button v-for="(line,i) in lines" :key="i" type="button" class="lyric-line plain-button" :class="i===active?'current':i<active?'past':'future'" :data-active="i===active" :disabled="!seekable||typeof line.time_ms!=='number'" @click="emit('seek',line)"><b>{{line.text||'···'}}</b><small v-if="translation&&line.translation">{{line.translation}}</small></button>
    <p v-if="!lines.length&&emptyText" class="empty-state">{{emptyText}}</p>
  </div>
</template>
<style scoped>
.compact-lyrics.live-lyrics{flex:1;height:0;min-height:0;max-height:none;padding:0 6px!important;gap:9.6px;scrollbar-width:thin;overscroll-behavior:contain;scrollbar-gutter:stable both-edges}
.compact-lyrics.live-lyrics::before,.compact-lyrics.live-lyrics::after{content:"";flex:0 0 50%}
.compact-lyrics.live-lyrics .lyric-line{padding:6px 4px;width:100%;text-align:center;text-shadow:none;color:var(--muted);opacity:1;overflow-wrap:anywhere;background:transparent}
.compact-lyrics .lyric-line b,.compact-lyrics .lyric-line.current b{font-size:14px;font-weight:550;line-height:1.4;letter-spacing:0}
.compact-lyrics .lyric-line small,.compact-lyrics .lyric-line.current small{font-size:13px;line-height:1.4;margin-top:2.3px;color:inherit}
.compact-lyrics.live-lyrics .lyric-line:not(.current){opacity:.65}
.compact-lyrics.live-lyrics .lyric-line.current,.compact-lyrics.live-lyrics .lyric-line:hover{color:var(--accent)}
</style>

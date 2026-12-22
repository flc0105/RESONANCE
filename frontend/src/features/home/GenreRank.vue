<script setup>
import {computed,ref} from 'vue'
import {Clock} from 'lucide-vue-next'
import UiTooltip from '../../shared/ui/UiTooltip.vue'
import {genreTotal,genreSegments} from './genre-ring.js'
const props=defineProps({rows:{type:Array,required:true},detail:Boolean,duration:{type:Function,required:true},target:{type:Function,required:true}})
const total=computed(()=>genreTotal(props.rows))
const segments=computed(()=>genreSegments(props.rows))
const activeIndex=ref(null)
const activeGenre=computed(()=>activeIndex.value===null?null:segments.value[activeIndex.value]||null)
function selectSegment(event){
  const target=event.target?.closest?.('[data-genre-index]')
  if(!target){activeIndex.value=null;return}
  const index=Number(target.getAttribute('data-genre-index'))
  activeIndex.value=Number.isInteger(index)&&index>=0&&index<segments.value.length?index:null
}
</script>
<template>
  <UiTooltip v-if="!detail" block anchor-cursor="default" :label="activeGenre?activeGenre.name+' · '+duration(activeGenre.seconds):'流派聆听时长分布'" :disabled="!activeGenre" :focusable="false" follow-pointer @dismiss="activeIndex=null">
    <div class="genre-chart" @pointermove="selectSegment" @focusin="selectSegment">
      <div class="genre-plot">
        <svg viewBox="0 0 120 120" role="img" aria-label="流派聆听时长分布" class="genre-ring">
          <g v-for="(row,i) in segments" :key="row.id??'rest'" :data-genre-index="i" :color="row.color" fill-rule="evenodd">
            <title>{{row.name}} · {{duration(row.seconds)}} · {{row.length.toFixed(1)}}%</title>
            <!-- Keep the original inner edge interactive as the visible arc expands. -->
            <path :d="row.path" fill="transparent"/>
            <path :d="row.path" fill="currentColor" class="genre-segment" :class="{'is-active':activeIndex===i}"/>
          </g>
        </svg>
      </div>
      <div class="genre-legend"><component v-for="(row,i) in segments" :key="row.id??'rest'" :is="row.id===null?'span':'RouterLink'" :to="row.id===null?undefined:target(row)" :data-genre-index="i" :title="row.name+' · '+duration(row.seconds)+' · '+row.length.toFixed(1)+'%'" class="genre-label" :class="{'is-active':activeIndex===i}"><i :style="{color:row.color}"/><span class="genre-name">{{row.name}}</span><span class="genre-percent">{{row.length.toFixed(1)}}%</span></component></div>
    </div>
    <template #content>
      <strong class="genre-tooltip-name">{{activeGenre?.name}}</strong>
      <span class="genre-tooltip-duration"><Clock class="ic"/><span>播放时长</span><b>{{duration(activeGenre.seconds)}}</b></span>
    </template>
  </UiTooltip>
  <div v-else class="genre-detail"><RouterLink v-for="row in rows" :key="row.id" :to="target(row)"><span>{{row.name}}</span><span>{{duration(row.seconds)}} · {{(total?100*row.seconds/total:0).toFixed(1)}}%</span></RouterLink></div>
</template>
<style scoped>
.genre-chart{display:flex;width:100%;flex:1 1 auto;flex-direction:column;gap:16px;min-width:0;min-height:0;container-type:inline-size}
.genre-plot{display:grid;place-items:center;flex:1;min-width:0;padding:4px 0}
.genre-ring{display:block;width:min(100%,290px);height:auto;aspect-ratio:1;overflow:visible}
.genre-segment{transform-box:view-box;transform-origin:center;transition:transform .24s cubic-bezier(.2,.8,.2,1),filter .18s ease}
.genre-segment.is-active{transform:scale(1.05);filter:drop-shadow(0 1.4px 1.8px color-mix(in srgb,currentColor 35%,transparent))}
.genre-tooltip-name{display:block;font-size:13px;font-weight:650;line-height:1.35;color:var(--text)}
.genre-tooltip-duration{display:flex;align-items:center;gap:7px;color:var(--muted);font-size:11px;white-space:nowrap}
.genre-tooltip-duration .ic{width:13px;height:13px;flex:none}
.genre-tooltip-duration b{margin-left:auto;color:var(--text);font-size:12px;font-variant-numeric:tabular-nums;font-weight:650}
.genre-legend{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 16px;width:100%;font-size:12px;margin-top:auto}
.genre-label{display:grid;grid-template-columns:8px minmax(0,1fr) auto;align-items:center;gap:7px;min-width:0;min-height:18px}
.genre-label i{width:8px;height:8px;border-radius:50%;background:currentColor;transition:box-shadow .18s ease}
.genre-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.genre-percent{font-variant-numeric:tabular-nums;color:var(--muted);font-size:11px;white-space:nowrap}
.genre-label:hover,.genre-label.is-active,.genre-label.is-active .genre-percent{color:var(--accent)}
.genre-label.is-active i{box-shadow:0 0 0 3px color-mix(in srgb,currentColor 22%,transparent)}
@container(max-width:255px){.genre-legend{grid-template-columns:1fr;gap:8px}.genre-ring{width:min(100%,230px)}}
.genre-detail{display:grid;gap:12px}.genre-detail a{display:flex;justify-content:space-between;gap:12px;color:var(--text);font-size:13px}.genre-detail a:hover{color:var(--accent)}
@media(prefers-reduced-motion:reduce){.genre-segment,.genre-label i{transition:none}.genre-segment.is-active{transform:none}}
</style>

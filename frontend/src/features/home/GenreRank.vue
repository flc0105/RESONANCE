<script setup>
import {computed} from 'vue'
import {genreTotal,genreSegments} from './genre-ring.js'
const props=defineProps({rows:{type:Array,required:true},detail:Boolean,duration:{type:Function,required:true},target:{type:Function,required:true}})
const total=computed(()=>genreTotal(props.rows))
const segments=computed(()=>genreSegments(props.rows))
</script>
<template>
  <div v-if="!detail" class="genre-chart">
    <div class="genre-plot"><svg viewBox="0 0 120 120" role="img" aria-label="流派聆听时长分布" class="genre-ring">
      <circle v-for="row in segments" :key="row.id??'rest'" cx="60" cy="60" r="48" pathLength="100" fill="none" :stroke="row.color" stroke-width="10" stroke-linecap="butt" :stroke-dasharray="row.dash" :stroke-dashoffset="row.offset" transform="rotate(-90 60 60)"><title>{{row.name}} · {{duration(row.seconds)}} · {{row.length.toFixed(1)}}%</title></circle>
    </svg></div>
    <div class="genre-legend"><component v-for="row in segments" :key="row.id??'rest'" :is="row.id===null?'span':'RouterLink'" :to="row.id===null?undefined:target(row)" :title="row.name+' · '+duration(row.seconds)+' · '+row.length.toFixed(1)+'%'" class="genre-label"><i :style="{background:row.color}"/><span class="genre-name">{{row.name}}</span><span class="genre-percent">{{row.length.toFixed(1)}}%</span></component></div>
  </div>
  <div v-else class="genre-detail"><RouterLink v-for="row in rows" :key="row.id" :to="target(row)"><span>{{row.name}}</span><span>{{duration(row.seconds)}} · {{(total?100*row.seconds/total:0).toFixed(1)}}%</span></RouterLink></div>
</template>
<style scoped>
.genre-chart{display:flex;flex:1;flex-direction:column;gap:16px;min-width:0;container-type:inline-size}
.genre-plot{display:grid;place-items:center;flex:1;min-width:0;padding:4px 0}
.genre-ring{display:block;width:min(100%,224px);height:auto;aspect-ratio:1}
.genre-legend{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 16px;width:100%;font-size:12px;margin-top:auto}
.genre-label{display:grid;grid-template-columns:8px minmax(0,1fr) auto;align-items:center;gap:7px;min-width:0;min-height:18px}
.genre-label i{width:8px;height:8px;border-radius:50%}.genre-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.genre-percent{font-variant-numeric:tabular-nums;color:var(--muted);font-size:11px;white-space:nowrap}.genre-label:hover{color:var(--accent)}
@container(max-width:255px){.genre-legend{grid-template-columns:1fr;gap:8px}.genre-ring{width:min(100%,192px)}}
.genre-detail{display:grid;gap:12px}.genre-detail a{display:flex;justify-content:space-between;gap:12px;color:var(--text);font-size:13px}.genre-detail a:hover{color:var(--accent)}
</style>

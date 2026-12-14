<script setup>
import UiProgress from '../../shared/ui/UiProgress.vue'
import {qualityOptions} from '../playback/stream-quality.js'
import {useDownloads} from './downloads-store.js'
const props=defineProps({jobs:{type:Array,required:true}})
const downloads=useDownloads()
function percent(job){return /^\d+%$/.test(job.progress)?Number.parseInt(job.progress):null}
</script>
<template>
  <div class="download-tasks" aria-live="polite">
    <div v-for="job in props.jobs" :key="job.id" class="download-task">
      <div class="download-task-copy"><strong>{{job.track.title}}</strong><small>{{job.track.artist}} · {{qualityOptions.find(o=>o.value===job.quality)?.label}}</small><small :class="{'error-text':job.status==='failed'}">{{job.progress}}<template v-if="job.error"> · {{job.error}}</template></small>
        <UiProgress v-if="job.status==='running'||job.status==='cancelling'" :value="percent(job)" :max="100" :aria-label="job.track.title+' 下载进度'"/>
      </div>
      <button v-if="['queued','running','cancelling'].includes(job.status)" type="button" class="btn" :disabled="job.status==='cancelling'" @click="downloads.cancel(job.id)">取消下载</button>
    </div>
    <p v-if="!props.jobs.length" class="empty-state">暂无下载任务</p>
  </div>
</template>
<style scoped>
.download-task{display:flex;align-items:center;gap:12px;padding:10px 0;border-bottom:1px solid var(--line);min-width:0}.download-task:last-child{border-bottom:0}.download-task-copy{display:grid;gap:4px;flex:1;min-width:0}.download-task-copy strong,.download-task-copy small{overflow-wrap:anywhere}.download-task-copy small{color:var(--muted)}.download-task-copy small.error-text{color:var(--danger,#d66)}.download-task progress{height:6px}.download-task>.btn{flex:none}
</style>

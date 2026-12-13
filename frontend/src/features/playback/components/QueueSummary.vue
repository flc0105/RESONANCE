<script setup>
defineProps({remaining:{type:Number,default:0},total:{type:Number,default:null}})
</script>
<template>
  <div v-if="remaining>0||total!==null" class="queue-summary">
    <p v-if="remaining>0">其他 <strong>{{remaining}}</strong> 首歌曲</p>
    <p v-if="total!==null" class="queue-source-note">来源共 {{total}} 首 · 自动补充</p>
  </div>
</template>
<style scoped>
.queue-summary{margin:0 0 12px;padding:14px 4px 8px;border-top:1px solid var(--line);text-align:center;color:var(--muted);font-size:12px;line-height:1.5}
.queue-summary strong{font-weight:600;color:var(--text);font-variant-numeric:tabular-nums}
.queue-source-note{font-size:11px}
.queue-summary p+p{margin-top:4px}
</style>

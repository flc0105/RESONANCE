<script setup>
import {ID} from './index.js'
import ScanReport from '../shared/ScanReport.vue'
defineProps({context:{type:Object,required:true}})
const checks=[['header','文件头'],['flac','FLAC -t'],['pcm','PCM MD5']]
</script>
<template>
  <ScanReport :context="context" :extension-id="ID" intro="检查 FLAC 文件头、音频帧及 PCM MD5。非 FLAC 曲目将跳过。" :checks="checks" :labels="{no_md5:'无 MD5'}">
    <template #details="{row}"><details v-if="row.detail.length||row.md5"><summary>检查详情</summary><p v-if="row.md5" class="mono">STREAMINFO MD5: {{row.md5}}</p><p v-for="(line,i) in row.detail" :key="i">{{line}}</p></details></template>
  </ScanReport>
</template>

<style scoped>
:deep(.no_md5){color:#bd9354}
</style>

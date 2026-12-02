<script setup>
import ScanReport from '../shared/ScanReport.vue'
defineProps({context:{type:Object,required:true}})
const checks=[['tags','标签结构'],['padding','Padding'],['layout','块布局']]
</script>
<template>
  <ScanReport :context="context" endpoint="/extensions/mora/scans" intro="检查 mora 标签结构、Padding 长度及 Metadata 块布局。非 mora 曲目将跳过。" :checks="checks" :labels="{not_applicable:'—'}"/>
</template>

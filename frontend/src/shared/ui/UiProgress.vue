<script setup>
defineProps({value:Number,max:{type:Number,default:100}})
</script>
<template><progress :value="value==null?undefined:value" :max="max"/></template>
<style scoped>
progress{width:100%;accent-color:var(--accent)}
</style>

<script setup>
import IsrcConfirmDialog from '../shared/catalog/IsrcConfirmDialog.vue'
defineProps({context:{type:Object,required:true}})
const emit=defineEmits(['result'])
</script>
<template><IsrcConfirmDialog :conflicts="context.conflicts" @decision="v=>emit('result',v)"/></template>

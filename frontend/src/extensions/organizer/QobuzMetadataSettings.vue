<script setup>
import QobuzSettings from '../qobuz/QobuzSettings.vue'
defineProps({context:Object})
const emit=defineEmits(['close','result'])
</script>
<template><QobuzSettings metadata-only @close="emit('close')"/></template>

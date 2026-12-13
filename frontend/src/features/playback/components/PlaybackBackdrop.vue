<script setup>
import Cover from '../../library/components/Cover.vue'
defineProps({cover:String})
</script>
<template><div class="playback-backdrop" aria-hidden="true"><Cover :cover="cover" alt=""/></div></template>
<style scoped>
.playback-backdrop{position:absolute;inset:0;z-index:-1;overflow:hidden;pointer-events:none}
.playback-backdrop :deep(img.art){position:absolute;display:block;top:50%;left:50%;width:max(112%,calc(100% + 128px));height:max(112%,calc(100% + 128px));max-width:none;max-height:none;aspect-ratio:auto;object-fit:cover;border:0;border-radius:0;box-shadow:none;transform:translate(-50%,-50%);filter:blur(32px) brightness(.45);opacity:.72}
.playback-backdrop :deep(.cover-empty){display:none}
html[data-theme="light"] .playback-backdrop :deep(img.art){filter:blur(32px);opacity:.28}
</style>

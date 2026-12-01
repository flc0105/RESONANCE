<script setup>
import Cover from './Cover.vue'
defineProps({cover:String})
</script>
<template><div class="playback-backdrop" aria-hidden="true"><Cover :cover="cover" alt=""/></div></template>
<style scoped>
.playback-backdrop{position:absolute;inset:0;z-index:-1;overflow:hidden;pointer-events:none}
.playback-backdrop :deep(img.art){display:block;width:100%;height:100%;max-width:none;max-height:none;aspect-ratio:auto;object-fit:cover;border:0;border-radius:0;box-shadow:none;transform:scale(1.12);filter:blur(32px) brightness(.45);opacity:.72}
.playback-backdrop :deep(.cover-empty){display:none}
html[data-theme="light"] .playback-backdrop :deep(img.art){filter:blur(32px);opacity:.28}
</style>

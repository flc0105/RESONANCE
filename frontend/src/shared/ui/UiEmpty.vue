<script setup>
defineProps({title:String,description:String,compact:Boolean})
</script>
<template><div class="ui-empty" :class="{'ui-empty-compact':compact}" role="status"><svg viewBox="0 0 120 100" fill="none" aria-hidden="true"><ellipse cx="60" cy="87" rx="45" ry="7" fill="currentColor" opacity=".07"/><path d="M29 31 43 15h34l14 16v42a5 5 0 0 1-5 5H34a5 5 0 0 1-5-5V31Z" fill="currentColor" opacity=".08"/><path d="M29 31 43 15h34l14 16M29 31v42a5 5 0 0 0 5 5h52a5 5 0 0 0 5-5V31H72l-6 10H54l-6-10H29Z" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" opacity=".55"/><path d="M43 22h34M46 53h28M50 61h20" stroke="currentColor" stroke-linecap="round" stroke-width="2" opacity=".3"/></svg><strong v-if="title">{{title}}</strong><span v-if="description">{{description}}</span></div></template>
<style scoped>
.ui-empty{flex:1;min-height:140px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:var(--muted);gap:8px;padding:16px}.ui-empty svg{width:112px;height:auto}.ui-empty strong{font-size:14px;font-weight:500}.ui-empty span{font-size:12px;line-height:1.6}.ui-empty-compact{min-height:0;padding:6px;gap:4px}.ui-empty-compact svg{width:66px}.ui-empty-compact strong{font-size:12px}
</style>

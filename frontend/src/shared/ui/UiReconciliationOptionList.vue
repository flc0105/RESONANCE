<script setup>
defineProps({maxHeight:{type:String,default:'min(320px,36dvh)'},label:String})
</script>
<template>
  <div class="ui-reconciliation-option-list" role="group" :aria-label="label" :style="{maxHeight}">
    <slot/>
  </div>
</template>
<style scoped>
.ui-reconciliation-option-list{display:flex;flex-direction:column;gap:2px;flex:none;min-width:0;min-height:0;overflow:auto;overscroll-behavior:contain;border:1px solid var(--line);border-radius:9px;padding:4px;scrollbar-width:thin;scrollbar-color:var(--line2) transparent}
</style>

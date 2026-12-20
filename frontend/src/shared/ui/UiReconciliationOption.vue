<script setup>
import {ArrowRight,Check} from 'lucide-vue-next'
defineProps({selected:Boolean,disabled:Boolean,ariaLabel:String,indicator:{type:Boolean,default:true}})
const emit=defineEmits(['select'])
</script>
<template>
  <button type="button" class="ui-reconciliation-option" :class="{selected}" :aria-pressed="selected" :aria-label="ariaLabel||undefined" :disabled="disabled" @click="emit('select')">
    <div v-if="$slots.cover" class="ui-reconciliation-option-cover"><slot name="cover"/></div>
    <div class="ui-reconciliation-option-content"><slot/></div>
    <span v-if="indicator" class="ui-reconciliation-option-indicator" aria-hidden="true">
      <slot name="indicator"><Check v-if="selected" class="ic"/><ArrowRight v-else class="ic"/></slot>
    </span>
  </button>
</template>
<style scoped>
.ui-reconciliation-option{display:flex;align-items:center;gap:10px;width:100%;min-width:0;flex:none;padding:8px 9px;border:1px solid transparent;border-radius:7px;background:none;color:var(--text);text-align:left;font:inherit;cursor:pointer}
.ui-reconciliation-option:hover:not(:disabled),.ui-reconciliation-option.selected{background:var(--surface2);border-color:var(--line2)}
.ui-reconciliation-option.selected{border-color:var(--accent)}
.ui-reconciliation-option:disabled{cursor:not-allowed;opacity:.6}
.ui-reconciliation-option-cover{display:flex;align-items:center;justify-content:center;flex:none}
.ui-reconciliation-option-content{display:block;flex:1;min-width:0}
.ui-reconciliation-option-indicator{display:grid;place-items:center;flex:none;width:16px;height:16px;color:var(--muted)}
.ui-reconciliation-option.selected .ui-reconciliation-option-indicator{color:var(--accent)}
.ui-reconciliation-option-indicator .ic{width:16px;height:16px}
</style>

<script setup>
import {Check} from 'lucide-vue-next'
defineProps({
  sourceLabel:{type:String,required:true},
  targetLabel:{type:String,required:true},
  targetSelected:Boolean
})
</script>
<template>
  <div class="ui-reconciliation-compare">
    <section class="ui-reconciliation-compare-card">
      <div class="ui-reconciliation-compare-label">{{sourceLabel}}</div>
      <div class="ui-reconciliation-compare-content"><slot name="source"/></div>
    </section>
    <section class="ui-reconciliation-compare-card" :class="{selected:targetSelected}">
      <div class="ui-reconciliation-compare-label"><span>{{targetLabel}}</span><Check v-if="targetSelected" class="ic"/></div>
      <div class="ui-reconciliation-compare-content"><slot name="target"/></div>
    </section>
  </div>
</template>
<style scoped>
.ui-reconciliation-compare{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;min-width:0;width:100%}
.ui-reconciliation-compare-card{display:grid;align-content:start;gap:10px;min-width:0;padding:12px;border:1px solid var(--line);border-radius:10px}
.ui-reconciliation-compare-card.selected{border-color:var(--accent)}
.ui-reconciliation-compare-label{display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:12px;color:var(--muted)}
.ui-reconciliation-compare-card.selected .ui-reconciliation-compare-label{color:var(--accent)}
.ui-reconciliation-compare-label .ic{width:16px;height:16px;flex:none}
.ui-reconciliation-compare-content{display:grid;align-content:start;gap:10px;min-width:0}
@media(max-width:680px){.ui-reconciliation-compare{grid-template-columns:minmax(0,1fr)}.ui-reconciliation-compare-card{padding:10px}}
</style>

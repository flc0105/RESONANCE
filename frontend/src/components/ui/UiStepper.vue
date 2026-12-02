<script setup>
import {Check} from 'lucide-vue-next'
defineProps({steps:{type:Array,required:true},current:{type:Number,required:true},view:{type:Number,default:null},navigable:Boolean,disabled:Boolean})
const emit=defineEmits(['select'])
</script>
<template>
  <ol class="ui-stepper" aria-label="操作进度">
    <li v-for="(step,i) in steps" :key="step" :class="{done:i<current,reached:i===current,current:i===(view??current)}">
      <component :is="navigable?'button':'span'" class="step-control" :type="navigable?'button':undefined" :disabled="navigable&&(disabled||i>current)?true:undefined" :aria-current="i===(view??current)?'step':undefined" @click="navigable&&!disabled&&i<=current&&emit('select',i)">
        <span class="step-number"><Check v-if="i<current&&i!==(view??current)" class="ic"/><template v-else>{{i+1}}</template></span><span class="step-label">{{step}}</span>
      </component>
    </li>
  </ol>
</template>
<style scoped>
.ui-stepper{display:flex;align-items:flex-start;list-style:none;margin:0;padding:0;gap:0;min-width:0}.ui-stepper li{flex:1;display:flex;align-items:center;gap:8px;min-width:0;color:var(--muted);font-size:13px;position:relative}.ui-stepper li:not(:last-child)::after{content:'';height:1px;background:var(--line2);flex:1;margin:0 12px 0 4px}.step-control{display:flex;align-items:center;gap:8px;min-width:0;color:inherit;font:inherit;border:0;padding:0;background:transparent;text-align:left}.step-control:enabled{cursor:pointer}.step-control:enabled:hover .step-label{color:var(--accent)}.step-control:focus-visible{outline:2px solid var(--accent);outline-offset:3px;border-radius:4px}.step-control:disabled{cursor:default;opacity:.65}.current .step-control:disabled{opacity:1}.step-number{flex:none;width:26px;height:26px;border:1px solid var(--line2);border-radius:50%;display:grid;place-items:center;font-size:12px;font-variant-numeric:tabular-nums;background:var(--surface2)}.step-number .ic{width:15px;height:15px}.step-label{white-space:nowrap}.ui-stepper li.current{color:var(--accent);font-weight:650}.current .step-number{background:var(--accent);border-color:var(--accent);color:var(--surface)}.reached:not(.current) .step-number,.done:not(.current) .step-number{color:var(--accent);border-color:var(--accent);background:transparent}.ui-stepper li.done::after{background:var(--accent)}.ui-stepper li:last-child{flex:0 0 auto}@media(max-width:740px){.ui-stepper li{flex:1!important;flex-direction:column;gap:5px;font-size:11px}.ui-stepper li:not(:last-child)::after{position:absolute;top:13px;left:calc(50% + 18px);width:calc(100% - 36px);margin:0}.step-control{flex-direction:column;gap:5px}.step-number{width:25px;height:25px}}
</style>

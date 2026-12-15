<script setup>
import {RefreshCw} from 'lucide-vue-next'
import QualitySelector from './QualitySelector.vue'
import IconButton from '../../../shared/ui/IconButton.vue'
defineProps({qualityPanel:Boolean,outputRefreshLabel:String,steps:Array,isCurrent:Boolean,offline:Boolean,transfer:Object,outputProbePending:Boolean,outputProbeFailed:Boolean,outputRefreshDisabled:Boolean})
const emit=defineEmits(['refresh-output'])
</script>
<template><div class="section-head"><div><div class="eyebrow">AUDIO SIGNAL PATH</div><h1>音频链路</h1><p>{{isCurrent?'查看当前播放的音频规格':offline?'已下载曲目的音频规格 · 尚未播放':'原始音频规格 · 尚未播放'}}</p></div></div><div class="signal-layout" :class="{'native-signal':!qualityPanel}"><div class="panel signal-panel"><div v-for="(step,i) in steps" :key="i" class="signal-step"><div class="step-icon" :class="step[4]"><component :is="step[0]" class="ic"/></div><div><small>0{{i+1}} · {{step[1]}}</small><strong>{{step[2]}}</strong><p v-if="step[3]">{{step[3]}}</p><p v-if="step[1]==='OUTPUT'&&outputProbeFailed" role="status">测量未完成，请重试。</p><details v-if="step[5]?.length" class="signal-facts"><summary>Details</summary><p v-for="fact in step[5]" :key="fact">{{fact}}</p></details></div><IconButton v-if="step[1]==='OUTPUT'&&isCurrent" class="signal-refresh" :icon="RefreshCw" :label="outputRefreshLabel" :active="outputProbePending" :disabled="outputRefreshDisabled" @click="emit('refresh-output')"/></div></div><div v-if="qualityPanel" class="panel"><div class="panel-title">音质</div><QualitySelector signal-path :current="isCurrent"/><p v-if="offline" class="note-small">使用已下载文件的实际规格。</p><template v-if="transfer"><dl class="kv"><div><dt>原始文件</dt><dd>{{transfer.sourceSize}}</dd></div><div><dt>传输文件</dt><dd>{{transfer.streamSize}}</dd></div><div><dt>体积变化</dt><dd>{{transfer.sizeChange}}</dd></div><div><dt>缓存</dt><dd>{{transfer.cache}}</dd></div></dl></template></div></div></template>
<style scoped>
.signal-step .step-icon.conversion{color:#e5b461;background:color-mix(in srgb,currentColor 12%,var(--surface));border-color:color-mix(in srgb,currentColor 45%,var(--surface))}
.signal-step .step-icon.error{color:#ef929b;background:color-mix(in srgb,currentColor 12%,var(--surface));border-color:color-mix(in srgb,currentColor 45%,var(--surface))}
:global([data-theme="light"] .signal-step .step-icon.conversion){color:#986000}
:global([data-theme="light"] .signal-step .step-icon.error){color:#b83240}
.signal-facts{font-size:12px;color:var(--muted)}.signal-facts summary{cursor:pointer}.signal-step>div:nth-child(2){flex:1;min-width:0}.signal-refresh{flex:none;margin-left:auto;align-self:center}
</style>

<style scoped>
.native-signal{grid-template-columns:minmax(0,1fr)}
</style>

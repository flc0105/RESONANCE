<script setup>
import {RefreshCw} from 'lucide-vue-next'
import QualitySelector from './QualitySelector.vue'
import IconButton from '../../../shared/ui/IconButton.vue'
import {fileSize} from '../stream-quality'
defineProps({qualitySelection:Boolean,outputRefreshLabel:String,steps:Array,isCurrent:Boolean,offline:Boolean,resource:Object,outputProbePending:Boolean})
const emit=defineEmits(['refresh-output'])
</script>
<template><div class="section-head"><div><div class="eyebrow">AUDIO SIGNAL PATH</div><h1>音频链路</h1><p>{{isCurrent?'查看当前播放的音频规格':offline?'已下载曲目的音频规格 · 尚未播放':'原始音频规格 · 尚未播放'}}</p></div></div><div class="signal-layout" :class="{'native-signal':!qualitySelection}"><div class="panel signal-panel"><div v-for="(step,i) in steps" :key="i" class="signal-step"><div class="step-icon" :class="step[4]"><component :is="step[0]" class="ic"/></div><div><small>0{{i+1}} · {{step[1]}}</small><strong>{{step[2]}}</strong><p v-if="step[3]">{{step[3]}}</p></div><IconButton v-if="step[1]==='OUTPUT'&&isCurrent" class="signal-refresh" :icon="RefreshCw" :label="outputRefreshLabel" :active="outputProbePending" @click="emit('refresh-output')"/></div></div><div v-if="qualitySelection" class="panel"><div class="panel-title">音质</div><QualitySelector signal-path :current="isCurrent"/><p v-if="offline" class="note-small">使用已下载文件的实际规格。</p><template v-if="resource?.stream"><dl class="kv"><div><dt>原始文件</dt><dd>{{fileSize(resource.source.size)}}</dd></div><div><dt>传输文件</dt><dd>{{fileSize(resource.stream.size)}}</dd></div><div><dt>体积变化</dt><dd>{{resource.source.size?(resource.stream.size<=resource.source.size?'减少 ':'增加 ')+Math.abs((1-resource.stream.size/resource.source.size)*100).toFixed(1)+'%':'未知'}}</dd></div><div><dt>缓存</dt><dd>{{resource.mode==='local'?'离线下载':resource.transport==='temporary'?'播放缓存':resource.mode==='transcoded'?(resource.cache_hit?'命中缓存':'已转码完成'):'无需转码'}}</dd></div></dl></template></div></div></template>
<style scoped>
.signal-step .step-icon.conversion{color:#e5b461;background:color-mix(in srgb,currentColor 12%,var(--surface));border-color:color-mix(in srgb,currentColor 45%,var(--surface))}
.signal-step .step-icon.error{color:#ef929b;background:color-mix(in srgb,currentColor 12%,var(--surface));border-color:color-mix(in srgb,currentColor 45%,var(--surface))}
:global([data-theme="light"] .signal-step .step-icon.conversion){color:#986000}
:global([data-theme="light"] .signal-step .step-icon.error){color:#b83240}
.signal-step>div:nth-child(2){flex:1;min-width:0}.signal-refresh{flex:none;margin-left:auto;align-self:center}
</style>

<style scoped>
.native-signal{grid-template-columns:minmax(0,1fr)}
</style>

<script setup>
import {computed} from 'vue'
import {usePlayer} from '../stores/player'
import {qualityOptions,streamLabel,fileSize} from '../stream-quality'
import UiSelect from './ui/UiSelect.vue'
const p=usePlayer();const props=defineProps({compact:Boolean})
const options=computed(()=>qualityOptions.map(o=>({...o,label:props.compact?({original:'Original',flac96:'24/96',flac48:'24/48',flac44:'16/44.1'})[o.value]||o.label:o.label,disabled:o.value!=='original'&&(p.capabilities.ffmpeg===false||p.capabilities.ffprobe===false)})))
</script>
<template><div class="quality-selector" :class="{compact}"><UiSelect aria-label="播放音质" :model-value="p.qualityId" :options="options" :compact="compact" @update:model-value="p.setQuality($event)"/><template v-if="!compact"><p v-if="p.preparation" class="note-small" role="status">{{p.preparation}}</p><p v-else-if="p.resource?.stream" class="note-small">实际流：{{streamLabel(p.resource.stream)}} · {{fileSize(p.resource.stream.size)}}</p><p v-if="p.capabilities.ffmpeg===false||p.capabilities.ffprobe===false" class="error-text">FFmpeg / FFprobe 未安装。Original 仍可使用。</p></template></div></template>

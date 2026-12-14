<script setup>
import {computed} from 'vue'
import {usePlayer} from '../player'
import {selectableQualityOptions,streamLabel,fileSize} from '../stream-quality'
import UiSelect from '../../../shared/ui/UiSelect.vue'
import {getWorkspace} from '../../../app/workspace'
const offline=!getWorkspace().online;const p=usePlayer();const props=defineProps({compact:Boolean,signalPath:Boolean,current:Boolean})
const options=computed(()=>selectableQualityOptions(p.quality.capabilities,props.compact))
</script>
<template><div class="quality-selector" :class="{compact}"><UiSelect v-if="!offline" aria-label="播放音质" :model-value="p.quality.id" :options="options" :compact="compact" @update:model-value="p.setQuality($event)"/><span v-else class="pill">{{streamLabel(p.resource?.stream)||'—'}}</span><template v-if="signalPath"><p v-if="!offline&&(p.quality.capabilities.ffmpeg===false||p.quality.capabilities.ffprobe===false)&&!(current&&p.resourceError?.message?.includes('请安装 FFmpeg 和 FFprobe'))" class="error-text">转码不可用，可使用 Original</p></template><template v-else-if="!compact"><p v-if="p.preparation" class="note-small" role="status">{{p.preparation}}</p><p v-else-if="p.resource?.stream" class="note-small">实际流：{{streamLabel(p.resource.stream)}} · {{fileSize(p.resource.stream.size)}}</p><p v-if="p.quality.capabilities.ffmpeg===false||p.quality.capabilities.ffprobe===false" class="error-text">FFmpeg / FFprobe 未安装。Original 仍可使用。</p></template></div></template>

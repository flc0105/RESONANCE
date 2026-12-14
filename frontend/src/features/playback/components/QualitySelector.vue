<script setup>
import {computed} from 'vue'
import {usePlayer} from '../player'
import {selectableQualityOptions} from '../stream-quality'
import UiSelect from '../../../shared/ui/UiSelect.vue'
import {getWorkspace} from '../../../app/workspace'
const offline=!getWorkspace().online;const p=usePlayer();const props=defineProps({compact:Boolean,signalPath:Boolean,current:Boolean})
const options=computed(()=>selectableQualityOptions(p.qualityControl?.capabilities,props.compact))
</script>
<template><div v-if="p.qualityControl" class="quality-selector" :class="{compact}"><UiSelect v-if="!offline" aria-label="播放音质" :model-value="p.qualityControl.id" :options="options" :compact="compact" @update:model-value="p.qualityControl.select($event)"/><span v-else class="pill">{{p.qualityControl.streamLabel||'—'}}</span><template v-if="signalPath"><p v-if="!offline&&(p.qualityControl.capabilities.ffmpeg===false||p.qualityControl.capabilities.ffprobe===false)&&!(current&&p.qualityControl.errorMessage?.includes('请安装 FFmpeg 和 FFprobe'))" class="error-text">转码不可用，可使用 Original</p></template><template v-else-if="!compact"><p v-if="p.qualityControl.preparation" class="note-small" role="status">{{p.qualityControl.preparation}}</p><p v-else-if="p.qualityControl.streamSize" class="note-small">实际流：{{p.qualityControl.streamLabel}} · {{p.qualityControl.streamSize}}</p><p v-if="p.qualityControl.capabilities.ffmpeg===false||p.qualityControl.capabilities.ffprobe===false" class="error-text">FFmpeg / FFprobe 未安装。Original 仍可使用。</p></template></div></template>

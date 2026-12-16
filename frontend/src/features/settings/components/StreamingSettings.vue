<script setup>
import {ref,onMounted} from 'vue'
import {api} from '../../../core/http/api'
import {usePlayer} from '../../playback/player'
import {useLibrary} from '../../library/library'
import {qualityOptions,fileSize} from '../../playback/stream-quality'
import UiSelect from '../../../shared/ui/UiSelect.vue'
import UiCheckbox from '../../../shared/ui/UiCheckbox.vue'
import SettingsPanel from '../../../shared/ui/SettingsPanel.vue'
import SettingField from '../../../shared/ui/SettingField.vue'
const props=defineProps({config:{type:Object,required:true},busy:Boolean,canSave:Boolean,showQuality:Boolean});const emit=defineEmits(['save']);const p=usePlayer(),l=useLibrary();const stats=ref(null),working=ref(false)
const caps=[128,256,512,1024,2048,5120,10240].map(value=>({value,label:value>=1024?`${value/1024} GiB`:`${value} MiB`}))
const ttls=[1,6,24,48,72,168].map(value=>({value,label:value>=24?`${value/24} 天`:`${value} 小时`}))
const deviceOptions=[{value:'default',label:'跟随服务器默认音质'},...qualityOptions]
async function refresh(clear=false){if(working.value)return;working.value=true;try{stats.value=await api('/cache/audio',clear?'DELETE':'GET');if(clear)l.notify('未使用缓存已清理')}catch(e){l.fail(e)}finally{working.value=false}}
onMounted(()=>refresh())
</script>
<template><SettingsPanel title="音质与转码缓存" description="按需转码并缓存音频。">
  <SettingField label="服务器默认音质"><UiSelect :disabled="busy" v-model="config.default_quality" :options="qualityOptions" aria-label="服务器默认音质"/></SettingField>
  <SettingField v-if="showQuality" label="本设备音质" description="本浏览器独立保存，立即生效"><UiSelect :model-value="p.qualityControl.override||'default'" :options="deviceOptions" aria-label="本设备音质" @update:model-value="p.qualityControl.select($event==='default'?null:$event)"/></SettingField>
  <SettingField label="缓存容量上限" description="优先回收最久未使用的缓存，播放中的缓存可暂时超出上限。"><UiSelect :disabled="busy" v-model="config.max_cache_mib" :options="caps" aria-label="缓存容量上限"/></SettingField>
  <SettingField label="缓存有效期" description="最后访问时间"><UiSelect :disabled="busy" v-model="config.ttl_hours" :options="ttls" aria-label="缓存有效期"/></SettingField>
  <SettingField label="下一首预转码"><UiCheckbox :disabled="busy" v-model="config.prefetch">启用</UiCheckbox></SettingField>
  <SettingField label="自动清理过期缓存"><UiCheckbox :disabled="busy" v-model="config.auto_clean">启用</UiCheckbox></SettingField>
  <template v-if="stats">
    <SettingField label="转码缓存" class="cache-status-field"><div class="cache-summary"><span>{{fileSize(stats.bytes)}} · {{stats.files}} 个缓存</span><small class="muted">{{stats.running}} 转码中 · {{stats.queued}} 等待 · {{stats.protected}} 受保护</small></div></SettingField>
    <SettingField label="转码环境" class="cache-status-field"><span :class="stats.ffmpeg&&stats.ffprobe?'muted':'error-text'">{{stats.ffmpeg&&stats.ffprobe?'FFmpeg Ready':'FFmpeg / FFprobe 未就绪'}}</span></SettingField>
  </template>
  <template #footer><button class="btn" :disabled="working" @click="refresh()">刷新缓存统计</button><button class="btn" :disabled="working" @click="refresh(true)">清理未使用缓存</button><button class="btn primary" :disabled="!canSave" @click="emit('save')">保存设置</button></template>
</SettingsPanel></template>

<style scoped>
.cache-status-field{align-items:start;font-size:13px;line-height:1.5}
.cache-status-field :deep(.setting-control-label){font-size:inherit;line-height:inherit}
.cache-status-field :deep(.setting-control){font-size:inherit;line-height:inherit}
.cache-summary{display:grid;gap:3px;line-height:inherit;overflow-wrap:anywhere}
.cache-summary small{font-size:12px;line-height:1.55}
</style>

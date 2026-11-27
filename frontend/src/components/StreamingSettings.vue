<script setup>
import {ref,onMounted} from 'vue'
import {api} from '../api'
import {usePlayer} from '../stores/player'
import {useLibrary} from '../stores/library'
import {qualityOptions,fileSize} from '../stream-quality'
import UiSelect from './ui/UiSelect.vue'
import UiCheckbox from './ui/UiCheckbox.vue'
import SettingsPanel from './ui/SettingsPanel.vue'
import SettingField from './ui/SettingField.vue'
const props=defineProps({config:{type:Object,required:true},busy:Boolean});const emit=defineEmits(['save']);const p=usePlayer(),l=useLibrary();const stats=ref(null),working=ref(false)
const caps=[128,256,512,1024,2048,5120,10240].map(value=>({value,label:value>=1024?`${value/1024} GiB`:`${value} MiB`}))
const ttls=[1,6,24,48,72,168].map(value=>({value,label:value>=24?`${value/24} 天`:`${value} 小时`}))
const deviceOptions=[{value:'default',label:'跟随服务器默认音质'},...qualityOptions]
async function refresh(clear=false){working.value=true;try{stats.value=await api('/cache/audio',clear?'DELETE':'GET');if(clear)l.notify('未使用缓存已清理')}catch(e){l.fail(e)}finally{working.value=false}}
onMounted(()=>refresh())
</script>
<template><SettingsPanel title="音质与转码缓存" description="完整文件按需转码；原始音乐库保持只读。默认单个 FFmpeg 工作线程。">
  <SettingField label="服务器默认音质"><UiSelect v-model="config.default_quality" :options="qualityOptions" aria-label="服务器默认音质"/></SettingField>
  <SettingField label="本设备音质" description="本浏览器独立保存，立即生效"><UiSelect :model-value="p.qualityOverride||'default'" :options="deviceOptions" aria-label="本设备音质" @update:model-value="p.setQuality($event==='default'?null:$event)"/></SettingField>
  <SettingField label="缓存容量上限" description="LRU；正在使用的文件可能暂时超过上限"><UiSelect v-model="config.max_cache_mib" :options="caps" aria-label="缓存容量上限"/></SettingField>
  <SettingField label="缓存有效期" description="最后访问时间"><UiSelect v-model="config.ttl_hours" :options="ttls" aria-label="缓存有效期"/></SettingField>
  <SettingField label="下一首预转码"><UiCheckbox v-model="config.prefetch">启用</UiCheckbox></SettingField>
  <SettingField label="自动清理过期缓存"><UiCheckbox v-model="config.auto_clean">启用</UiCheckbox></SettingField>
  <div v-if="stats" class="stream-cache-status"><div><strong>{{fileSize(stats.bytes)}} · {{stats.files}} 个缓存</strong><p class="note-small">{{stats.running}} 转码中 · {{stats.queued}} 等待 · {{stats.protected}} 受保护</p></div><span class="pill">{{stats.ffmpeg&&stats.ffprobe?'FFmpeg Ready':'FFmpeg / FFprobe 未就绪'}}</span></div>
  <p class="note-small">缓存位于 data/cache/audio。未使用缓存可删除；播放中的资源通过访问租约暂时保护。此处不是客户端离线下载。</p>
  <template #footer><button class="btn" :disabled="working" @click="refresh()">刷新缓存统计</button><button class="btn" :disabled="working" @click="refresh(true)">清理未使用缓存</button><button class="btn primary" :disabled="busy" @click="emit('save')">保存设置</button></template>
</SettingsPanel></template>

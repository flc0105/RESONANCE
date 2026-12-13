<script setup>
import {ref} from 'vue'
import SettingsPanel from '../../shared/ui/SettingsPanel.vue'
import SettingField from '../../shared/ui/SettingField.vue'
import UiSelect from '../../shared/ui/UiSelect.vue'
import {cachePolicy,write,warmShell} from './state.js'
import {clearPlaybackCache} from './playback'
import {usePlayer} from '../playback/player'
import {useLibrary} from '../library/library'
import {useDownloads} from './downloads-store.js'
const p=usePlayer(),l=useLibrary(),downloads=useDownloads()
const value=ref(cachePolicy()),shellBusy=ref(false)
async function updateShell(){if(shellBusy.value)return;if(downloads.busy()){l.notify('请等待下载完成或取消下载');return}shellBusy.value=true;try{if(await warmShell()){p.leaveMode();if(location.pathname==='/')location.reload();else location.replace('/')}else l.fail(new Error('离线入口更新失败，请检查网络或联系管理员。'))}finally{shellBusy.value=false}}
async function clearCache(){try{await clearPlaybackCache();l.notify('临时播放缓存已清理')}catch(e){l.fail(e)}}
function change(v){value.value=v;write('cache',v)}
</script>
<template><SettingsPanel title="播放缓存"><SettingField label="本设备播放缓存" description="按需加载随播放读取音频；完整缓存同时下载整首曲目。切换后下次加载曲目时生效。"><template #default="{id}"><UiSelect :id="id" :model-value="value" @update:model-value="change" :options="[{value:'range',label:'按需加载'},{value:'full',label:'完整缓存'}]" aria-label="播放缓存策略"/></template></SettingField><template #footer><button class="btn" :disabled="shellBusy" @click="updateShell">{{shellBusy?'正在更新…':'更新离线入口'}}</button><button class="btn" @click="clearCache">清理临时缓存</button></template></SettingsPanel></template>

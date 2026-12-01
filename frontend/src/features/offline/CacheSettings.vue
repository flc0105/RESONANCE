<script setup>
import {ref} from 'vue'
import SettingsPanel from '../../components/ui/SettingsPanel.vue'
import SettingField from '../../components/ui/SettingField.vue'
import UiSelect from '../../components/ui/UiSelect.vue'
import {cachePolicy,write,warmShell} from './state.js'
import {clearPlaybackCache} from './playback'
import {usePlayer} from '../../stores/player'
import {useLibrary} from '../../stores/library'
import {useDownloads} from './downloads-store.js'
const p=usePlayer(),l=useLibrary(),downloads=useDownloads()
const value=ref(cachePolicy()),shellBusy=ref(false)
async function updateShell(){if(shellBusy.value)return;if(downloads.busy()){l.notify('请等待下载完成或取消下载');return}shellBusy.value=true;try{if(await warmShell()){p.leaveMode();if(location.pathname==='/')location.reload();else location.replace('/')}else l.fail(new Error('未能刷新离线入口，请检查生产构建和网络'))}finally{shellBusy.value=false}}
async function clearCache(){try{await clearPlaybackCache();l.notify('临时存储已清理')}catch(e){l.fail(e)}}
function change(v){value.value=v;write('cache',v)}
</script>
<template><SettingsPanel title="播放缓存"><SettingField label="本设备播放缓存策略" description="完整缓存仅用于当前曲目，可能增加流量；下一次加载音频时生效。"><template #default="{id}"><UiSelect :id="id" :model-value="value" @update:model-value="change" :options="[{value:'range',label:'Range 206（默认）'},{value:'full',label:'完整音频缓存'}]" aria-label="播放缓存策略"/></template></SettingField><template #footer><button class="btn" :disabled="shellBusy" @click="updateShell">{{shellBusy?'正在更新…':'更新离线入口'}}</button><button class="btn" @click="clearCache">清理临时缓存</button></template></SettingsPanel></template>

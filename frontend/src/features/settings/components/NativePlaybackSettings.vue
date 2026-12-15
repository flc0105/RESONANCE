<script setup>
import {computed,ref,watch} from 'vue'
import {Globe,Server,RefreshCw,CheckCircle2,AlertCircle} from 'lucide-vue-next'
import UiChoiceGroup from '../../../shared/ui/UiChoiceGroup.vue'
import {usePlayer} from '../../playback/player.js'
import {useNativeConfiguration} from '../../playback/native-controller.js'
import {useLibrary} from '../../library/library.js'
import SettingField from '../../../shared/ui/SettingField.vue'
import UiSelect from '../../../shared/ui/UiSelect.vue'
import UiCheckbox from '../../../shared/ui/UiCheckbox.vue'
const p=usePlayer(),native=useNativeConfiguration(),l=useLibrary(),mode=ref(p.playbackTarget),caps=ref(null),mpvPath=ref(''),checkedPath=ref(null),device=ref(null),exclusive=ref(false),exclusiveChannelWorkaround=ref(true),busy=ref(false),error=ref(''),keepPlaying=ref(false)
const emit=defineEmits(['draft-mode'])
const modes=[{id:'browser',label:'Browser',icon:Globe},{id:'native',label:'Native',icon:Server}]
const options=computed(()=>{const rows=[{value:'',label:'暂不选择'},...(caps.value?.devices||[]).map(d=>({value:d.id,label:d.label}))];if(device.value&&!rows.some(x=>x.value===device.value))rows.push({value:device.value,label:'设备不可用',disabled:true});return rows})
const selected=computed(()=>caps.value?.devices.find(d=>d.id===device.value))
const runtime=computed(()=>p.playbackTarget==='native'&&native.runtime?.device===device.value?native.runtime:null)
const pathChecked=computed(()=>checkedPath.value===mpvPath.value&&caps.value?.available)
const selectedRate=computed(()=>runtime.value?.hardware?.rate||selected.value?.rate)
const maxRate=computed(()=>Math.max(0,...(selected.value?.rates||[]).map(r=>r.max)))
const locked=computed(()=>busy.value||p.switchingTarget)
const showNative=computed(()=>mode.value==='native')
const deviceReady=computed(()=>!!selected.value&&!!pathChecked.value)
const canChooseDevice=computed(()=>!locked.value&&!!pathChecked.value)
const canChooseExclusive=computed(()=>!locked.value&&deviceReady.value&&!!caps.value?.exclusive)
const showKeepPlaying=computed(()=>!showNative.value&&p.playbackTarget==='native'&&p.playing)
const showSave=computed(()=>showNative.value||mode.value!==p.playbackTarget)
async function probe(){
  checkedPath.value=null
  const c=await native.probe(mpvPath.value);caps.value=c
  if(c.mpvPath&&c.available)mpvPath.value=c.mpvPath
  if(c.available&&!c.exclusive)exclusive.value=false
  checkedPath.value=mpvPath.value
  return c
}
async function refresh(initial=false){if(locked.value)return;busy.value=true;error.value='';try{
  if(initial){const s=await native.read();mpvPath.value=s.mpvPath;device.value=s.device;exclusive.value=s.exclusive;exclusiveChannelWorkaround.value=s.exclusiveChannelWorkaround}
  await probe()
}catch(e){checkedPath.value=null;error.value=e.message}finally{busy.value=false}}
function applyConfiguration(result){
  const s=result.settings;caps.value=result.capabilities;mpvPath.value=s.mpvPath;checkedPath.value=s.mpvPath;device.value=s.device;exclusive.value=s.exclusive;exclusiveChannelWorkaround.value=s.exclusiveChannelWorkaround
}
async function save(){if(locked.value||!showSave.value)return;busy.value=true;error.value='';try{
  const result=await p.setPlaybackTarget(mode.value,{keepPlaying:keepPlaying.value,...(mode.value==='native'?{configuration:{mpvPath:mpvPath.value,device:device.value,exclusive:exclusive.value,exclusiveChannelWorkaround:exclusiveChannelWorkaround.value,checkedPath:checkedPath.value,capabilities:caps.value}}:{})})
  if(result.configuration){applyConfiguration(result.configuration);if(!result.configuration.canEnter){l.notify('mpv 路径已保存，请选择输出设备');return}}
  l.notify('设置已保存')
}catch(e){if(e.configuration)applyConfiguration(e.configuration);if(e.capabilities){caps.value=e.capabilities;checkedPath.value=mpvPath.value;if(e.capabilities.available&&!e.capabilities.exclusive)exclusive.value=false}error.value=e.message}finally{busy.value=false}}
watch(mpvPath,()=>{if(!busy.value)error.value=''})
watch(()=>p.playbackTarget,v=>{mode.value=v})
watch(mode,v=>{emit('draft-mode',v);if(v==='native')refresh(true)},{immediate:true})
</script>
<template>
  <form class="playback-settings" @submit.prevent="save">
    <SettingField label="播放模式" description="Browser 在当前浏览器输出；Native 在服务端指定设备输出。">
      <UiChoiceGroup class="playback-modes" v-model="mode" :items="modes" label="播放模式" :disabled="locked"><template #default="{item}"><component :is="item.icon" class="ic"/>{{item.label}}</template></UiChoiceGroup>
    </SettingField>
    <template v-if="showNative">
      <SettingField label="mpv 路径" description="留空从 PATH 自动查找，保存时自动检测。"><template #default="{id}">
        <input :id="id" v-model="mpvPath" class="field" placeholder="留空从 PATH 自动查找" :disabled="locked" spellcheck="false" :aria-invalid="!!(caps?.error&&checkedPath===mpvPath)"/>
        <span class="mpv-status" :class="{available:pathChecked}" role="status"><CheckCircle2 v-if="pathChecked" class="ic"/><AlertCircle v-else-if="caps?.error&&checkedPath===mpvPath" class="ic"/>{{busy?'检测中…':pathChecked?'mpv 可用':caps?.error&&checkedPath===mpvPath?'mpv 不可用':'待检测'}}</span>
      </template></SettingField>
      <SettingField label="输出设备"><template #default="{id}"><div class="native-device"><UiSelect :id="id" v-model="device" :options="options" :disabled="!canChooseDevice" placeholder="请选择 Native 输出设备"/><button type="button" class="btn" :disabled="locked" @click="refresh()"><RefreshCw class="ic"/>刷新设备</button></div></template></SettingField>
      <SettingField label="独占模式" description="匹配音源采样率。更改路径、设备或独占设置会暂停播放。"><template #default="{id}"><UiCheckbox :id="id" v-model="exclusive" :disabled="!canChooseExclusive">启用</UiCheckbox></template></SettingField>
      <SettingField v-if="exclusive" label="mpv 声道兼容修正" description="修正独占模式下的声道选择错误。更改后暂停播放。"><template #default="{id}"><UiCheckbox :id="id" v-model="exclusiveChannelWorkaround" :disabled="!canChooseExclusive">启用</UiCheckbox></template></SettingField>
      <SettingField v-if="deviceReady" label="设备采样率"><span class="note-small">{{selectedRate?selectedRate/1000+' kHz':'—'}}</span></SettingField>
      <SettingField v-if="deviceReady&&maxRate" label="最高采样率"><span class="note-small">{{maxRate/1000}} kHz</span></SettingField>
      <SettingField v-if="deviceReady&&p.playbackTarget==='native'" label="实际独占"><span class="note-small" :class="{available:runtime?.exclusive}">{{runtime?.exclusive?'已独占':'未独占'}}</span></SettingField>
    </template>
    <SettingField v-if="showKeepPlaying" label="切换后继续 Native 播放"><template #default="{id}"><UiCheckbox :id="id" v-model="keepPlaying" :disabled="locked">保留服务端播放</UiCheckbox></template></SettingField>
    <p v-if="error||(mode==='native'&&checkedPath===mpvPath&&caps?.error)" class="error-text" role="status">{{error||caps.error}}</p>
    <div v-if="showSave" class="settings-form-actions"><button type="submit" class="btn primary" :disabled="locked">{{busy?'处理中…':'保存播放设置'}}</button></div>
  </form>
</template>
<style scoped>
.playback-modes{display:flex;gap:8px;flex-wrap:wrap}.playback-modes :deep(.btn){min-width:108px;justify-content:center}.playback-modes :deep(.btn.active){border-color:var(--accent);color:var(--accent);background:color-mix(in srgb,var(--accent) 9%,var(--surface))}
.mpv-status{display:flex;align-items:center;gap:7px;margin-top:6px;font-size:11px;color:var(--muted)}.mpv-status .ic{width:14px;height:14px}.available{color:var(--green)}
.native-device{display:flex;align-items:center;gap:8px;min-width:0}.native-device :deep(.ui-select){flex:1;min-width:0}.native-device .btn{flex:none}.error-text{overflow-wrap:anywhere}
@media(max-width:350px){.native-device{flex-wrap:wrap}.native-device :deep(.ui-select){flex-basis:100%}}
</style>

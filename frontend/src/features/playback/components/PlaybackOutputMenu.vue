<script setup>
import {ref,computed,onBeforeUnmount,nextTick,useId} from 'vue'
import {useRouter} from 'vue-router'
import {openSettingsSection} from '../../../app/settings-navigation.js'
import {Globe,Server,Check,Speaker,Settings2} from 'lucide-vue-next'
import {usePlayer} from '../player.js'
import {useNativeConfiguration} from '../native-controller.js'
import {useLibrary} from '../../library/library.js'
import {listenForMenuDismiss} from '../../../shared/ui/dismiss-menu.js'
import UiCheckbox from '../../../shared/ui/UiCheckbox.vue'
const router=useRouter(),p=usePlayer(),l=useLibrary(),native=useNativeConfiguration(),open=ref(false),busy=ref(false),loading=ref(false),error=ref(''),caps=ref(null),settings=ref(null),keepPlaying=ref(false);let generation=0,dismiss=null
const trigger=ref(null),popup=ref(null),position=ref({}),uid=useId()
function place(){
 const r=trigger.value?.getBoundingClientRect();if(!r)return
 const w=document.documentElement.clientWidth,h=window.innerHeight,width=Math.min(340,w-16)
 const above=r.top-12,below=h-r.bottom-12,up=above>below
 position.value={left:Math.max(8,Math.min(r.right-width,w-width-8))+'px',width:width+'px',maxHeight:Math.max(0,up?above:below)+'px',...(up?{bottom:h-r.top+6+'px'}:{top:r.bottom+6+'px'})}
}
function outside(e){if(!trigger.value?.contains(e.target)&&!popup.value?.contains(e.target))close()}
function scroll(e){if(!popup.value?.contains(e.target))place()}
function unlisten(){dismiss?.();dismiss=null;window.removeEventListener('resize',place);window.removeEventListener('scroll',scroll,true)}
const isNative=computed(()=>p.playbackTarget==='native'),devices=computed(()=>caps.value?.devices||[])
const currentDevice=computed(()=>devices.value.find(d=>d.id===settings.value?.device))
async function load(){const token=++generation;loading.value=true;error.value='';try{const s=await native.read();if(token!==generation)return;settings.value=s;const c=await native.probe(s.mpvPath);if(token===generation)caps.value=c}catch(e){if(token===generation)error.value=e.message}finally{if(token===generation)loading.value=false}}
async function show(){if(open.value){close();return}if(busy.value||p.switchingTarget)return;keepPlaying.value=false;place();open.value=true;dismiss=listenForMenuDismiss({outside,escape:e=>{e.preventDefault();close(true)}});window.addEventListener('resize',place);window.addEventListener('scroll',scroll,true);if(isNative.value)load();await nextTick();if(open.value)popup.value?.focus({preventScroll:true})}
function openSettings(){if(busy.value||p.switchingTarget)return;close();openSettingsSection(router,'playback')}
function close(restore=false){open.value=false;generation++;loading.value=false;unlisten();caps.value=null;settings.value=null;error.value='';if(restore)trigger.value?.focus({preventScroll:true})}
async function switchMode(target){if(target===p.playbackTarget||busy.value||loading.value||p.switchingTarget)return;error.value='';busy.value=true;try{await p.setPlaybackTarget(target,{keepPlaying:target==='browser'&&keepPlaying.value});l.notify('已切换至 '+(target==='native'?'Native':'Browser'));if(target==='native'){if(open.value)await load()}else close()}catch(e){error.value=e.message}finally{busy.value=false}}
async function saveOutput(changes,message){
 if(busy.value||loading.value||p.switchingTarget||!settings.value||!caps.value?.available||!isNative.value)return
 const previous=settings.value,capabilities=caps.value;busy.value=true;error.value=''
 try{
  const s=await native.read()
  if(['device','mpvPath','exclusive','exclusiveChannelWorkaround'].some(key=>s[key]!==previous[key]))throw Error('输出设置已变化，请刷新后重试')
  const result=await p.setPlaybackTarget('native',{configuration:{...s,...changes,checkedPath:s.mpvPath,capabilities}})
  if(open.value){settings.value=result.configuration.settings;caps.value=result.configuration.capabilities}
  l.notify(message)
 }catch(e){error.value=e.message;if(open.value&&e.configuration){settings.value=e.configuration.settings;caps.value=e.configuration.capabilities}}
 finally{busy.value=false}
}
function chooseDevice(id){if(id!==settings.value?.device)return saveOutput({device:id},'已切换输出设备')}
function toggleExclusive(){
 if(!currentDevice.value||!caps.value?.exclusive)return
 const enabled=!settings.value.exclusive
 return saveOutput({exclusive:enabled},enabled?'已启用独占模式':'已关闭独占模式')
}
onBeforeUnmount(()=>{generation++;unlisten()})
</script>
<template><button ref="trigger" type="button" class="icon-btn output-menu-trigger" :class="{active:open}" aria-haspopup="dialog" :aria-controls="open?uid:undefined" :aria-label="'播放输出：'+(isNative?'Native · 切换设备':'Browser')" :aria-expanded="open" :title="isNative?'Native · 切换设备':'Browser'" :disabled="!open&&(busy||p.switchingTarget)" @click="show"><component :is="isNative?Server:Globe" class="ic"/></button><Teleport to="body"><div v-if="open" :id="uid" ref="popup" class="ui-select-popup playback-output-popover" :style="position" role="dialog" aria-label="播放输出" tabindex="-1"><div class="output-options"><button v-for="mode in ['browser','native']" :key="mode" type="button" class="output-option" :class="{selected:p.playbackTarget===mode}" :disabled="busy||loading||p.switchingTarget" @click="switchMode(mode)"><component :is="mode==='native'?Server:Globe" class="output-icon"/><span><strong>{{mode==='native'?'Native':'Browser'}}</strong><small>{{mode==='native'?'服务端音频设备':'当前浏览器'}}</small></span><Check v-if="p.playbackTarget===mode" class="ic output-check"/></button></div><UiCheckbox v-if="isNative&&p.playing" v-model="keepPlaying" :disabled="busy||loading||p.switchingTarget" class="output-keep">切换至 Browser 时保留服务端播放</UiCheckbox><template v-if="isNative"><div class="output-section"><strong>输出设备</strong><button type="button" class="btn" :disabled="busy||loading" @click="load()">刷新设备</button></div><p v-if="loading&&!settings" class="note-small" role="status">正在读取设备…</p><div class="output-options"><button v-for="device in devices" :key="device.id" type="button" class="output-option" :class="{selected:settings?.device===device.id}" :disabled="busy||loading||p.switchingTarget" @click="chooseDevice(device.id)"><Speaker class="output-icon"/><span><strong>{{device.label}}</strong><small v-if="device.rate">{{device.rate/1000}} kHz</small></span><Check v-if="settings?.device===device.id" class="ic output-check"/></button></div><p v-if="settings?.device&&!currentDevice&&!busy&&!loading" class="note-small">当前设备不可用</p><p class="note-small">切换设备会暂停 Native 播放。</p><button v-if="settings" type="button" role="switch" aria-label="独占模式" :aria-checked="settings.exclusive" :disabled="busy||loading||p.switchingTarget||!currentDevice||!caps?.exclusive" class="output-exclusive" @click="toggleExclusive"><span class="output-exclusive-copy"><strong>独占模式</strong><small>更改会暂停 Native 播放</small></span><span class="output-switch" aria-hidden="true"><i/></span></button></template><p v-if="error||caps?.error" class="error-text" role="alert">{{error||caps.error}}</p><div class="output-footer"><button type="button" class="btn" :disabled="busy||loading||p.switchingTarget" @click="openSettings"><Settings2 class="ic"/>播放设置</button></div></div></Teleport></template>
<style scoped>
.output-menu-trigger{flex:none}.playback-output-popover{box-sizing:border-box;padding:6px;display:grid;gap:4px}.output-options{display:grid;gap:2px}.output-option{display:flex;align-items:center;gap:12px;text-align:left;width:100%;border:0;background:transparent;color:var(--text);border-radius:6px;padding:10px 12px;cursor:pointer;min-width:0}.output-option:hover:not(:disabled){background:var(--surface2)}.output-option.selected{background:color-mix(in srgb,var(--accent) 16%,var(--surface));color:var(--accent)}.output-option>span{display:grid;gap:3px;flex:1;min-width:0;overflow-wrap:anywhere}.output-option small{font-size:11px;color:var(--muted)}.output-option:disabled{cursor:default;opacity:.65}.output-icon{width:21px;height:21px;flex:none}.output-check{color:var(--green);flex:none}.output-keep{margin:6px 8px;max-width:calc(100% - 16px);font-size:12px}.output-section{display:flex;justify-content:space-between;align-items:center;border-top:1px solid var(--line);padding:8px 8px 2px;font-size:12px}.output-section .btn,.output-footer .btn{min-height:27px;font-size:12px}.note-small,.error-text{margin:3px 8px;font-size:11px}.output-exclusive{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:10px 12px;margin:2px 0;border:0;border-top:1px solid var(--line);background:transparent;color:var(--text);text-align:left;width:100%;cursor:pointer;border-radius:6px}.output-exclusive:hover:not(:disabled){background:var(--surface2)}.output-exclusive:disabled{opacity:.6;cursor:default}.output-exclusive-copy{display:grid;gap:3px;min-width:0;font-size:13px}.output-exclusive-copy small{font-size:11px;color:var(--muted)}.output-switch{width:36px;height:20px;flex:none;border:1px solid var(--line);border-radius:999px;background:var(--surface2);padding:2px;display:flex;align-items:center;transition:background .15s,border-color .15s}.output-switch i{width:14px;height:14px;border-radius:50%;background:var(--muted);box-shadow:0 1px 3px #0002;transition:transform .15s,background .15s}.output-exclusive[aria-checked="true"] .output-switch{background:var(--green);border-color:var(--green)}.output-exclusive[aria-checked="true"] .output-switch i{transform:translateX(16px);background:#fff}.output-footer{display:flex;justify-content:flex-end;border-top:1px solid var(--line);padding:6px 8px 2px}
</style>

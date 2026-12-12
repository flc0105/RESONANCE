<script setup>
import {Mount} from '../extension-contracts.js'
import {computed,onMounted} from 'vue'
import {Puzzle,Settings} from 'lucide-vue-next'
import SettingsPanel from '../components/ui/SettingsPanel.vue'
import {useExtensions} from './host.js'
import {extensionName,extensionLoadError} from './registry.js'
const {management,managing,managementError,manage,actions,open}=useExtensions()
const settingsActions=computed(()=>actions(Mount.EXTENSION_SETTINGS))
onMounted(()=>manage())
function stateLabel(item){
  if(item.enabled&&extensionLoadError(item.id))return '界面加载失败'
  return item.state==='error'?'初始化失败':item.state==='stopping'?'停用中':item.state==='enabled'?'已启用':'已停用'
}
</script>
<template>
  <SettingsPanel v-if="management?.length||managing||managementError" title="插件管理">
    <div v-if="management?.length" class="extension-list" :aria-busy="managing">
      <div v-for="item in management" :key="item.id" class="extension-row">
        <span class="extension-symbol"><Puzzle class="ic"/></span>
        <div class="extension-identity"><strong>{{extensionName(item.id)}}</strong><small>{{item.id}}</small></div>
        <div class="extension-controls"><button v-for="action in settingsActions.filter(a=>a.extensionId===item.id&&item.state==='enabled'&&!extensionLoadError(item.id))" :key="action.key" type="button" class="icon-btn extension-config" :title="action.label" :aria-label="action.label" :disabled="managing" @click="open(action,{})"><Settings class="ic"/></button><button v-if="item.state==='error'&&!item.configError" class="btn" :disabled="managing" @click="manage(item.id,true)">重试</button><span class="extension-state" :class="{pending:item.state==='stopping',enabled:item.state==='enabled'&&!extensionLoadError(item.id),failed:item.state==='error'||(item.enabled&&extensionLoadError(item.id))}" :title="item.error||extensionLoadError(item.id)" role="status">{{stateLabel(item)}}</span></div>
        <button type="button" class="extension-toggle" role="switch" :aria-checked="item.enabled" :aria-label="extensionName(item.id)+' 启用'" :disabled="managing||item.configError" @click="manage(item.id,!item.enabled)"><span/></button>
      </div>
    </div>
    <p v-else-if="managing" class="muted" role="status">正在加载…</p>
    <p v-if="management?.some(item=>item.configError)" class="error-text" role="alert">{{management.find(item=>item.configError).error}}</p>
    <p v-if="management?.some(item=>item.enabled&&extensionLoadError(item.id))" class="error-text" role="alert">部分插件界面加载失败，请重新加载页面。</p>
    <div v-if="managementError" class="extension-error"><p class="error-text" role="alert">{{managementError}}</p><button class="btn" :disabled="managing" @click="manage()">重试</button></div>
  </SettingsPanel>
</template>
<style scoped>
.extension-list{display:grid;gap:0}
.extension-row{display:grid;grid-template-columns:36px minmax(0,1fr) auto auto;align-items:center;gap:12px;padding:12px 0}
.extension-row+.extension-row{border-top:1px solid var(--line)}
.extension-symbol{display:grid;place-items:center;width:36px;height:36px;border-radius:9px;background:var(--surface2);color:var(--accent)}
.extension-symbol .ic{width:19px;height:19px}
.extension-identity{display:grid;gap:3px;min-width:0;overflow-wrap:anywhere}
.extension-identity strong{font-size:14px;font-weight:600}
.extension-identity small{font-size:11px;color:var(--muted)}
.extension-controls{display:flex;align-items:center;justify-content:flex-end;gap:8px;min-width:0}.extension-config{flex:none;width:30px;height:30px}.extension-state{justify-self:end;border-radius:5px;padding:4px 7px;background:var(--surface2);color:var(--muted);font-size:11px;line-height:1.3;white-space:nowrap}
.extension-state.enabled{color:var(--green);background:color-mix(in srgb,var(--green) 12%,transparent)}
.extension-state.failed{color:var(--red)}
.extension-state.pending{color:var(--accent);background:color-mix(in srgb,var(--accent) 12%,transparent)}
.extension-toggle{display:flex;align-items:center;width:36px;height:22px;padding:3px;border:1px solid var(--line2);border-radius:12px;background:var(--surface2);cursor:pointer;transition:background .15s,border-color .15s}
.extension-toggle span{display:block;width:14px;height:14px;border-radius:50%;background:var(--muted);transition:transform .15s}
.extension-toggle[aria-checked=true]{background:var(--accent);border-color:var(--accent)}
.extension-toggle[aria-checked=true] span{background:var(--surface);transform:translateX(14px)}
.extension-toggle:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.extension-toggle:disabled{opacity:.6;cursor:default}
.extension-error{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:10px}
@media(max-width:480px){.extension-row{grid-template-columns:32px minmax(0,1fr) auto;gap:6px 9px}.extension-symbol{width:32px;height:32px;grid-row:span 2}.extension-identity{grid-column:2}.extension-controls{grid-column:2;grid-row:auto;justify-content:flex-start;flex-wrap:wrap}.extension-toggle{grid-column:3;grid-row:1 / span 2}}
</style>

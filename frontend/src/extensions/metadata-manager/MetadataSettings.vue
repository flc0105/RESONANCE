<script setup>
import {SettingsAction} from '../../extension-contracts.js'
import {MetadataAction} from '../shared/catalog/contracts.js'
import {ref,computed,defineAsyncComponent,onMounted,onBeforeUnmount} from 'vue'
import {ChevronRight} from 'lucide-vue-next'
import UiDialog from '../../components/ui/UiDialog.vue'
import UiTabs from '../../components/ui/UiTabs.vue'
import UiSelect from '../../components/ui/UiSelect.vue'
import {providerSettings} from '../shared/catalog/provider-settings.js'
import {dispatch} from '../dispatch.js'
import {metadataFields} from '../shared/catalog/fields.js'
import {metadataSourceLabel} from '../../metadata-source-labels.js'
const emit=defineEmits(['close'])
const tab=ref('profile'),profile=ref(null),fieldProviders=ref({}),factoryProfile=ref(null),busy=ref(false),error=ref(''),status=ref('')
const providerDetails=ref([]),providerPath=ref(''),providerErrors=ref({})
const settingsTabs=computed(()=>providerDetails.value.filter(p=>p.settings&&providerSettings[p.settings]).map(p=>({id:'provider:'+p.id,provider:p.id,label:providerSettings[p.settings].label,settings:p.settings})))
const tabs=computed(()=>[{id:'profile',label:'来源获取规范'},{id:'providers',label:'Providers'},...settingsTabs.value])
const settingsComponents=Object.fromEntries(Object.entries(providerSettings).map(([id,entry])=>[id,defineAsyncComponent(entry.component)]))
const settingsRefs=ref({}),visited=ref([])
const currentSettings=computed(()=>settingsRefs.value[tab.value])
const dialogBusy=computed(()=>busy.value||Object.values(settingsRefs.value).some(component=>Boolean(component?.busy)))
function selectTab(id){if(!dialogBusy.value&&tabs.value.some(t=>t.id===id)){tab.value=id;if(!visited.value.includes(id))visited.value.push(id)}}
function nameOf(id){return providerDetails.value.find(p=>p.id===id)?.sourceLabel||providerDetails.value.find(p=>p.id===id)?.label||metadataSourceLabel(id)}
const controller=new AbortController()
const copy=value=>JSON.parse(JSON.stringify(value))
const call=(action,params={})=>dispatch('metadata-manager',action,params,controller.signal)
const providerRequest=(provider,action,params,signal)=>dispatch('metadata-manager',MetadataAction.PROVIDER_SETTINGS,{provider,action,params},signal)
async function run(action,params={}){
  busy.value=true;error.value='';status.value=''
  try{const result=await call(action,params);if(controller.signal.aborted)return;profile.value=copy(result.profile);fieldProviders.value=result.fieldProviders;factoryProfile.value=result.factoryProfile;providerDetails.value=result.providerDetails||[];providerPath.value=result.providerPath||'';providerErrors.value=result.providerErrors||{};if(!tabs.value.some(t=>t.id===tab.value))tab.value='profile';if(action===SettingsAction.SAVE)status.value='已保存';else if(action===MetadataAction.PROVIDERS_RELOAD)status.value='已重新加载'}
  catch(e){if(!controller.signal.aborted)error.value=e.message}finally{if(!controller.signal.aborted)busy.value=false}
}
function move(values,i,step){const j=i+step;if(j<0||j>=values.length)return;[values[i],values[j]]=[values[j],values[i]];status.value=''}
function remove(values,i){values.splice(i,1);status.value=''}
function add(values,value){if(!values.includes(value)){values.push(value);status.value=''}}
function chipAction(values,i,action,scope,key){if(action==='action:up')move(values,i,-1);else if(action==='action:down')move(values,i,1);else if(action==='action:remove')remove(values,i);else if(action.startsWith('replace:')){const id=action.slice(8);if(options(scope,key).some(p=>p.value===id)){values[i]=id;status.value=''}}}
function chipOptions(values,i,provider,scope,key){return [{value:provider,label:nameOf(provider),disabled:!fieldProviders.value[scope][key].includes(provider)},...options(scope,key).map(p=>({value:'replace:'+p.value,label:p.label})),{value:'action:up',label:'提高优先级',disabled:i===0},{value:'action:down',label:'降低优先级',disabled:i===values.length-1},{value:'action:remove',label:'移除来源'}]}
function options(scope,key){return fieldProviders.value[scope][key].filter(p=>!profile.value[scope][key].includes(p)).map(p=>({value:p,label:nameOf(p)}))}
onMounted(()=>run(SettingsAction.GET));onBeforeUnmount(()=>controller.abort())
</script>
<template>
  <UiDialog :model-value="true" title="Metadata Manager" :busy="dialogBusy" dialog-class="metadata-settings-dialog" @update:model-value="v=>{if(!v)emit('close')}">
    <UiTabs class="mm-tabs" :items="tabs" :model-value="tab" id-prefix="mm" label="Metadata Manager 设置" :disabled="dialogBusy" @update:model-value="selectTab"/>
    <section v-for="entry in settingsTabs" v-show="tab===entry.id" :key="entry.id" :id="'mm-panel-'+entry.id" role="tabpanel" :aria-labelledby="'mm-tab-'+entry.id"><component v-if="visited.includes(entry.id)" :is="settingsComponents[entry.settings]" :ref="component=>{if(component)settingsRefs[entry.id]=component;else delete settingsRefs[entry.id]}" :request="(action,params,signal)=>providerRequest(entry.provider,action,params,signal)" v-bind="providerSettings[entry.settings].props" embedded/></section>
    <section v-show="tab==='providers'" id="mm-panel-providers" role="tabpanel" aria-labelledby="mm-tab-providers">
      <section class="mm-provider-list" v-for="p in providerDetails" :key="p.id"><div><strong>{{p.label}}</strong><p class="muted small">{{p.id}} · {{p.supported}} 个字段</p></div><span class="muted small">{{p.enabled?'已启用':'已停用'}}</span></section>
      <p v-for="(message,file) in providerErrors" :key="file" class="error-text small" role="alert">{{file}}：{{message}}</p>
      <p class="muted small mm-provider-path">{{providerPath}}</p>
      <button class="btn" :disabled="busy" @click="run(MetadataAction.PROVIDERS_RELOAD)">重新加载</button>
    </section>
    <section v-show="tab==='profile'" id="mm-panel-profile" role="tabpanel" aria-labelledby="mm-tab-profile">
    <template v-if="profile">
      <section v-for="scope in ['album','track']" :key="scope" class="mm-scope">
        <strong>{{scope==='album'?'Album':'Track'}}</strong>
        <div v-for="f in metadataFields[scope]" :key="f.key" class="mm-row">
          <span class="mm-label">{{f.label}}</span>
          <div class="mm-chain">
            <template v-for="(provider,i) in profile[scope][f.key]" :key="provider">
              <ChevronRight v-if="i" class="ic mm-arrow"/>
              <UiSelect compact class="mm-chip" :model-value="provider" :options="chipOptions(profile[scope][f.key],i,provider,scope,f.key)" :aria-label="f.label+' · '+nameOf(provider)+' 来源顺序'" :disabled="busy" @update:model-value="v=>chipAction(profile[scope][f.key],i,v,scope,f.key)"/>
            </template>
            <UiSelect v-if="options(scope,f.key).length" compact class="mm-add" :model-value="''" :options="[{value:'',label:'＋',disabled:true},...options(scope,f.key)]" :disabled="busy" :aria-label="f.label+' 添加来源'" @update:model-value="v=>add(profile[scope][f.key],v)"/>
          </div>
        </div>
      </section>
      <p class="muted small">单项获取默认选中首选平台，获取本页和批量补全按此顺序获取。</p>
    </template><p v-else-if="busy" class="muted">正在加载…</p>
    </section>
    <p v-if="error&&!tab.startsWith('provider:')" class="error-text" role="alert">{{error}} <button v-if="!profile" class="btn" @click="run(SettingsAction.GET)">重试</button></p><p v-if="status&&!tab.startsWith('provider:')" class="muted" role="status">{{status}}</p>
    <template #footer><button v-if="tab==='profile'" class="btn" :disabled="dialogBusy||!factoryProfile" @click="profile=copy(factoryProfile);status=''">恢复默认</button><button class="btn" :disabled="dialogBusy" @click="emit('close')">关闭</button><button v-if="tab==='profile'" class="btn primary" :disabled="dialogBusy||!profile" @click="run(SettingsAction.SAVE,{profile})">保存</button><button v-if="tab.startsWith('provider:')" class="btn primary" :disabled="dialogBusy||!currentSettings?.saved" @click="currentSettings?.save()">{{currentSettings?.busy==='save'?'保存中…':'保存'}}</button></template>
  </UiDialog>
</template>
<style scoped>
:global(.ui-dialog.metadata-settings-dialog){width:min(720px,calc(100vw - 32px));overflow:hidden}:global(.metadata-settings-dialog .ui-dialog-inner){display:flex;flex-direction:column;box-sizing:border-box;max-height:calc(100dvh - 34px)}:global(.metadata-settings-dialog .ui-dialog-head),:global(.metadata-settings-dialog .ui-dialog-footer){flex:none}:global(.metadata-settings-dialog .ui-dialog-content){min-height:0;overflow:auto}.mm-tabs{position:sticky;top:0;z-index:2;background:var(--surface);border-bottom:1px solid var(--line);margin-bottom:16px}.mm-tabs :deep(.ui-tab){flex:1 0 auto}.mm-scope{display:grid;gap:10px;padding:12px 0;border-bottom:1px solid var(--line)}.mm-row{display:grid;grid-template-columns:104px minmax(0,1fr);gap:10px;align-items:center}.mm-label{font-size:13px}.mm-chain{display:flex;align-items:center;gap:5px;flex-wrap:wrap;min-width:0}.mm-chip{display:flex;align-items:center;gap:3px;border:1px solid var(--line2);background:var(--surface2);border-radius:6px;padding:4px 6px;font-size:12px;white-space:nowrap}.mm-chip{min-width:0;width:auto;height:30px}.mm-arrow{width:12px;height:12px}.mm-arrow{color:var(--muted)}.mm-add{width:auto;min-width:0;font-size:12px;height:30px;padding:4px 7px}@media(max-width:480px){.mm-row{grid-template-columns:1fr;gap:5px}}
.mm-provider-list{display:flex;justify-content:space-between;align-items:center;padding:12px 0;border-bottom:1px solid var(--line)}.mm-provider-list p{margin:4px 0 0}.mm-provider-path{overflow-wrap:anywhere;margin:12px 0}</style>

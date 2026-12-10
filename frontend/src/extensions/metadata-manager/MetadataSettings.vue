<script setup>
import {SettingsAction} from '../../extension-contracts.js'
import {MetadataAction} from '../shared/catalog/contracts.js'
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import {ChevronRight} from 'lucide-vue-next'
import UiDialog from '../../components/ui/UiDialog.vue'
import UiSelect from '../../components/ui/UiSelect.vue'
import QobuzSettings from '../shared/QobuzSettings.vue'
import {dispatch} from '../dispatch.js'
import {metadataFields} from '../shared/catalog/fields.js'
const emit=defineEmits(['close'])
const tab=ref('profile'),profile=ref(null),fieldProviders=ref({}),factoryProfile=ref(null),busy=ref(false),error=ref(''),status=ref('')
const providerDetails=ref([]),providerPath=ref('')
const tabs=[{id:'profile',label:'来源获取规范'},{id:'providers',label:'Providers'},{id:'qobuz',label:'Qobuz 连接设置'}]
const qobuzSettings=ref(null),qobuzVisited=ref(false)
const dialogBusy=computed(()=>busy.value||Boolean(qobuzSettings.value?.busy))
function selectTab(id){if(!dialogBusy.value){tab.value=id;if(id==='qobuz')qobuzVisited.value=true}}
function tabKey(event,index){
  const next=({ArrowLeft:(index+tabs.length-1)%tabs.length,ArrowRight:(index+1)%tabs.length,Home:0,End:tabs.length-1})[event.key]
  if(next===undefined||dialogBusy.value)return
  event.preventDefault();selectTab(tabs[next].id);event.currentTarget.parentElement.children[next]?.focus()
}
function nameOf(id){return providerDetails.value.find(p=>p.id===id)?.sourceLabel||providerDetails.value.find(p=>p.id===id)?.label||id}
const controller=new AbortController()
const copy=value=>JSON.parse(JSON.stringify(value))
const call=(action,params={})=>dispatch('metadata-manager',action,params,controller.signal)
const qobuzRequest=(action,params,signal)=>dispatch('metadata-manager',({[SettingsAction.GET]:MetadataAction.QOBUZ_SETTINGS_GET,[SettingsAction.SAVE]:MetadataAction.QOBUZ_SETTINGS_SAVE,[SettingsAction.DISCOVER]:MetadataAction.QOBUZ_SETTINGS_DISCOVER,[SettingsAction.TEST]:MetadataAction.QOBUZ_SETTINGS_TEST})[action],params,signal)
async function run(action,params={}){
  busy.value=true;error.value='';status.value=''
  try{const result=await call(action,params);if(controller.signal.aborted)return;profile.value=copy(result.profile);fieldProviders.value=result.fieldProviders;factoryProfile.value=result.factoryProfile;providerDetails.value=result.providerDetails||[];providerPath.value=result.providerPath||'';if(action===SettingsAction.SAVE)status.value='已保存';else if(action===MetadataAction.PROVIDERS_RELOAD)status.value='已重新加载'}
  catch(e){if(!controller.signal.aborted)error.value=e.message}finally{if(!controller.signal.aborted)busy.value=false}
}
function move(values,i,step){const j=i+step;if(j<0||j>=values.length)return;[values[i],values[j]]=[values[j],values[i]];status.value=''}
function remove(values,i){if(values.length>1){values.splice(i,1);status.value=''}}
function add(values,value){if(!values.includes(value)){values.push(value);status.value=''}}
function chipAction(values,i,action,scope,key){if(action==='action:up')move(values,i,-1);else if(action==='action:down')move(values,i,1);else if(action==='action:remove')remove(values,i);else if(action.startsWith('replace:')){const id=action.slice(8);if(options(scope,key).some(p=>p.value===id)){values[i]=id;status.value=''}}}
function chipOptions(values,i,provider,scope,key){return [{value:provider,label:nameOf(provider),disabled:!fieldProviders.value[scope][key].includes(provider)},...options(scope,key).map(p=>({value:'replace:'+p.value,label:p.label})),{value:'action:up',label:'提高优先级',disabled:i===0},{value:'action:down',label:'降低优先级',disabled:i===values.length-1},{value:'action:remove',label:'移除来源',disabled:values.length===1}]}
function options(scope,key){return fieldProviders.value[scope][key].filter(p=>!profile.value[scope][key].includes(p)).map(p=>({value:p,label:nameOf(p)}))}
onMounted(()=>run(SettingsAction.GET));onBeforeUnmount(()=>controller.abort())
</script>
<template>
  <UiDialog :model-value="true" title="Metadata Manager" :busy="dialogBusy" dialog-class="metadata-settings-dialog" @update:model-value="v=>{if(!v)emit('close')}">
    <div class="mm-tabs" role="tablist" aria-label="Metadata Manager 设置">
      <button v-for="(item,index) in tabs" :key="item.id" :id="'mm-tab-'+item.id" type="button" class="mm-tab" role="tab" :aria-selected="tab===item.id" :aria-controls="'mm-panel-'+item.id" :tabindex="tab===item.id?0:-1" :disabled="dialogBusy" @click="selectTab(item.id)" @keydown="tabKey($event,index)">{{item.label}}</button>
    </div>
    <section v-show="tab==='qobuz'" id="mm-panel-qobuz" role="tabpanel" aria-labelledby="mm-tab-qobuz"><QobuzSettings v-if="qobuzVisited" ref="qobuzSettings" :request="qobuzRequest" metadata-only embedded/></section>
    <section v-show="tab==='providers'" id="mm-panel-providers" role="tabpanel" aria-labelledby="mm-tab-providers">
      <section class="mm-provider-list" v-for="p in providerDetails" :key="p.id"><div><strong>{{p.label}}</strong><p class="muted small">{{p.id}} · {{p.supported}} 个字段</p></div><span class="muted small">{{p.enabled?'已启用':'已停用'}}</span></section>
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
      <p class="muted small">单项获取默认选中首选平台，一键获取和批量补全按此顺序获取。</p>
    </template><p v-else-if="busy" class="muted">正在加载…</p>
    </section>
    <p v-if="error&&tab!=='qobuz'" class="error-text" role="alert">{{error}} <button v-if="!profile" class="btn" @click="run(SettingsAction.GET)">重试</button></p><p v-if="status&&tab!=='qobuz'" class="muted" role="status">{{status}}</p>
    <template #footer><button v-if="tab==='profile'" class="btn" :disabled="dialogBusy||!factoryProfile" @click="profile=copy(factoryProfile);status=''">恢复默认</button><button class="btn" :disabled="dialogBusy" @click="emit('close')">关闭</button><button v-if="tab==='profile'" class="btn primary" :disabled="dialogBusy||!profile" @click="run(SettingsAction.SAVE,{profile})">保存</button><button v-if="tab==='qobuz'" class="btn primary" :disabled="dialogBusy||!qobuzSettings?.saved" @click="qobuzSettings?.save()">{{qobuzSettings?.busy==='save'?'保存中…':'保存'}}</button></template>
  </UiDialog>
</template>
<style scoped>
:global(.ui-dialog.metadata-settings-dialog){width:min(720px,calc(100vw - 32px));overflow:hidden}:global(.metadata-settings-dialog .ui-dialog-inner){display:flex;flex-direction:column;box-sizing:border-box;max-height:calc(100dvh - 34px)}:global(.metadata-settings-dialog .ui-dialog-head),:global(.metadata-settings-dialog .ui-dialog-footer){flex:none}:global(.metadata-settings-dialog .ui-dialog-content){min-height:0;overflow:auto}.mm-tabs{position:sticky;top:0;z-index:2;background:var(--surface);display:flex;gap:0;align-items:stretch;border-bottom:1px solid var(--line);margin-bottom:16px;overflow-x:auto}.mm-tab{flex:1 0 auto;min-height:42px;padding:0 12px;border:0;border-bottom:2px solid transparent;border-radius:0;background:transparent;color:var(--muted);font-size:13px;white-space:nowrap;cursor:pointer}.mm-tab[aria-selected=true]{color:var(--text);font-weight:600;border-bottom-color:var(--accent)}.mm-tab:hover:not(:disabled){color:var(--text)}.mm-tab:focus-visible{outline:2px solid var(--accent);outline-offset:-3px}.mm-tab:disabled{opacity:.55;cursor:default}@media(max-width:480px){.mm-tab{padding:0 7px;font-size:12px;min-height:40px}}.mm-scope{display:grid;gap:10px;padding:12px 0;border-bottom:1px solid var(--line)}.mm-row{display:grid;grid-template-columns:104px minmax(0,1fr);gap:10px;align-items:center}.mm-label{font-size:13px}.mm-chain{display:flex;align-items:center;gap:5px;flex-wrap:wrap;min-width:0}.mm-chip{display:flex;align-items:center;gap:3px;border:1px solid var(--line2);background:var(--surface2);border-radius:6px;padding:4px 6px;font-size:12px;white-space:nowrap}.mm-chip{min-width:0;width:auto;height:30px}.mm-arrow{width:12px;height:12px}.mm-arrow{color:var(--muted)}.mm-add{width:auto;min-width:0;font-size:12px;height:30px;padding:4px 7px}@media(max-width:480px){.mm-row{grid-template-columns:1fr;gap:5px}}
.mm-provider-list{display:flex;justify-content:space-between;align-items:center;padding:12px 0;border-bottom:1px solid var(--line)}.mm-provider-list p{margin:4px 0 0}.mm-provider-path{overflow-wrap:anywhere;margin:12px 0}</style>

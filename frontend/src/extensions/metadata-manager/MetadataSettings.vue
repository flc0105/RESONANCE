<script setup>
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {ChevronRight} from 'lucide-vue-next'
import UiDialog from '../../components/ui/UiDialog.vue'
import UiSelect from '../../components/ui/UiSelect.vue'
import QobuzSettings from '../qobuz/QobuzSettings.vue'
import {dispatch} from '../dispatch.js'
const emit=defineEmits(['close'])
const tab=ref('profile'),profile=ref(null),capabilities=ref({}),defaults=ref(null),busy=ref(false),error=ref(''),status=ref('')
const labels={description:'Description',release_date:'Release Date',copyright:'Copyright',genre:'Genre',composer:'Composer',lyricist:'Lyricist',arranger:'Arranger',producer:'Producer',record_label:'Record Label',release_type:'Release Type',isrc:'ISRC'}
const providerDetails=ref([]),providerPath=ref('')
function nameOf(id){return providerDetails.value.find(p=>p.id===id)?.sourceLabel||providerDetails.value.find(p=>p.id===id)?.label||id}
const controller=new AbortController()
const copy=value=>JSON.parse(JSON.stringify(value))
const call=(action,params={})=>dispatch('metadata-manager',action,params,controller.signal)
async function run(action,params={}){
  busy.value=true;error.value='';status.value=''
  try{const result=await call(action,params);if(controller.signal.aborted)return;profile.value=copy(result.profile);capabilities.value=result.capabilities;defaults.value=result.defaults;providerDetails.value=result.providerDetails||[];providerPath.value=result.providerPath||'';if(action==='settings.save')status.value='已保存';else if(action==='providers.reload')status.value='已重新加载'}
  catch(e){if(!controller.signal.aborted)error.value=e.message}finally{if(!controller.signal.aborted)busy.value=false}
}
function move(values,i,step){const j=i+step;if(j<0||j>=values.length)return;[values[i],values[j]]=[values[j],values[i]];status.value=''}
function remove(values,i){if(values.length>1){values.splice(i,1);status.value=''}}
function add(values,value){if(!values.includes(value)){values.push(value);status.value=''}}
function chipAction(values,i,action){if(action==='up')move(values,i,-1);else if(action==='down')move(values,i,1);else if(action==='remove')remove(values,i)}
function chipOptions(values,i,provider){return [{value:provider,label:nameOf(provider),disabled:true},{value:'up',label:'提高优先级',disabled:i===0},{value:'down',label:'降低优先级',disabled:i===values.length-1},{value:'remove',label:'移除来源'}]}
function options(scope,key){return capabilities.value[scope][key].filter(p=>!profile.value[scope][key].includes(p)).map(p=>({value:p,label:nameOf(p)}))}
onMounted(()=>run('settings.get'));onBeforeUnmount(()=>controller.abort())
</script>
<template>
  <UiDialog v-if="tab!=='qobuz'" :model-value="true" title="Metadata Manager" :busy="busy" dialog-class="metadata-settings-dialog" @update:model-value="v=>{if(!v)emit('close')}">
    <div class="mm-tabs" role="group" aria-label="Metadata Manager 设置"><button class="btn" :class="{primary:tab==='profile'}" :disabled="busy" @click="tab='profile'">来源获取规范</button><button class="btn" :class="{primary:tab==='providers'}" :disabled="busy" @click="tab='providers'">Providers</button><button class="btn" :disabled="busy" @click="tab='qobuz'">Qobuz 连接设置</button></div>
    <template v-if="tab==='providers'">
      <section class="mm-provider-list" v-for="p in providerDetails" :key="p.id"><div><strong>{{p.label}}</strong><p class="muted small">{{p.id}} · {{p.supported}} 个字段</p></div><span class="muted small">{{p.enabled?'已启用':'已停用'}}</span></section>
      <p class="muted small mm-provider-path">{{providerPath}}</p>
      <button class="btn" :disabled="busy" @click="run('providers.reload')">重新加载</button>
    </template>
    <template v-else-if="profile">
      <section v-for="scope in ['album','track']" :key="scope" class="mm-scope">
        <strong>{{scope==='album'?'Album':'Track'}}</strong>
        <div v-for="(values,key) in profile[scope]" :key="key" class="mm-row">
          <span class="mm-label">{{labels[key]}}</span>
          <div class="mm-chain"><template v-if="scope==='track'&&key==='isrc'"><span class="mm-chip mm-fixed">Tag</span><ChevronRight class="ic mm-arrow"/></template>
            <template v-for="(provider,i) in values" :key="provider">
              <ChevronRight v-if="i" class="ic mm-arrow"/>
              <UiSelect v-if="values.length>1" compact class="mm-chip" :model-value="provider" :options="chipOptions(values,i,provider)" :aria-label="nameOf(provider)+' 来源顺序'" :disabled="busy" @update:model-value="v=>chipAction(values,i,v)"/>
              <span v-else class="mm-chip mm-fixed">{{nameOf(provider)}}</span>
            </template>
            <UiSelect v-if="options(scope,key).length" compact class="mm-add" :model-value="''" :options="[{value:'',label:'＋',disabled:true},...options(scope,key)]" :disabled="busy" :aria-label="labels[key]+' 添加来源'" @update:model-value="v=>add(values,v)"/>
          </div>
        </div>
      </section>
      <p class="muted small">一键获取按照从左到右的顺序获取。单一来源不进行跨平台回退。</p>
    </template><p v-else-if="busy" class="muted">正在加载…</p>
    <p v-if="error" class="error-text" role="alert">{{error}} <button v-if="!profile" class="btn" @click="run('settings.get')">重试</button></p><p v-if="status" class="muted" role="status">{{status}}</p>
    <template #footer><button v-if="tab==='profile'" class="btn" :disabled="busy||!defaults" @click="profile=copy(defaults);status=''">恢复默认</button><button class="btn" :disabled="busy" @click="emit('close')">关闭</button><button v-if="tab==='profile'" class="btn primary" :disabled="busy||!profile" @click="run('settings.save',{profile})">保存</button></template>
  </UiDialog>
  <QobuzSettings v-else metadata-only @close="tab='profile'"><template #header="{busy:connectionBusy}"><div class="mm-tabs" role="group" aria-label="Metadata Manager 设置"><button class="btn" :disabled="connectionBusy" @click="tab='profile'">来源获取规范</button><button class="btn primary" :aria-pressed="true">Qobuz 连接设置</button></div></template></QobuzSettings>
</template>
<style scoped>
:global(.ui-dialog.metadata-settings-dialog){width:min(720px,calc(100vw - 32px))}.mm-tabs{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px}.mm-scope{display:grid;gap:10px;padding:12px 0;border-bottom:1px solid var(--line)}.mm-row{display:grid;grid-template-columns:104px minmax(0,1fr);gap:10px;align-items:center}.mm-label{font-size:13px}.mm-chain{display:flex;align-items:center;gap:5px;flex-wrap:wrap;min-width:0}.mm-chip{display:flex;align-items:center;gap:3px;border:1px solid var(--line2);background:var(--surface2);border-radius:6px;padding:4px 6px;font-size:12px;white-space:nowrap}.mm-chip.mm-fixed{min-height:30px;padding:5px 9px}.mm-chip{min-width:0;width:auto;height:30px}.mm-arrow{width:12px;height:12px}.mm-arrow{color:var(--muted)}.mm-add{width:auto;min-width:0;font-size:12px;height:30px;padding:4px 7px}@media(max-width:480px){.mm-row{grid-template-columns:1fr;gap:5px}}
.mm-provider-list{display:flex;justify-content:space-between;align-items:center;padding:12px 0;border-bottom:1px solid var(--line)}.mm-provider-list p{margin:4px 0 0}.mm-provider-path{overflow-wrap:anywhere;margin:12px 0}</style>

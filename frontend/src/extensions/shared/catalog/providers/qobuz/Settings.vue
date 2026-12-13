<script setup>
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {SettingsAction} from '../../../../extension-contracts.js'
import {RefreshCw} from 'lucide-vue-next'
import UiDialog from '../../../../../shared/ui/UiDialog.vue'
import UiSelect from '../../../../../shared/ui/UiSelect.vue'
const props=defineProps({target:String,metadataOnly:Boolean,embedded:Boolean,request:{type:Function,required:true}})
const emit=defineEmits(['close','saved'])
const form=ref({app_id:'',app_secret:'',token:'',proxy:'',max_retries:5,retry_delay:2}),saved=ref(null)
const candidates=ref([]),candidate=ref(''),busy=ref('load'),error=ref(''),status=ref('')
const controller=new AbortController()
const call=(action,params={})=>props.request(action,params,controller.signal)
async function run(kind,fn){
  busy.value=kind;error.value='';status.value=''
  try{await fn()}catch(e){if(!controller.signal.aborted)error.value=e.message}
  finally{if(!controller.signal.aborted)busy.value=''}
}
async function load(){await run('load',async()=>{const data=await call(SettingsAction.GET);if(controller.signal.aborted)return;saved.value=data;error.value=data.error||'';Object.assign(form.value,{app_id:data.app_id,proxy:data.proxy||'',max_retries:data.max_retries,retry_delay:data.retry_delay})})}
function params(){const f=form.value;return {app_id:f.app_id,proxy:f.proxy,max_retries:f.max_retries,retry_delay:f.retry_delay,...(f.app_secret?{app_secret:f.app_secret}:{}),...(f.token?{token:f.token}:{})}}
async function discover(field){await run(field,async()=>{
  candidates.value=[];candidate.value=''
  const data=await call(SettingsAction.DISCOVER,{field,app_id:form.value.app_id,proxy:form.value.proxy,refresh:field==='app_id'})
  if(controller.signal.aborted)return
  if(field==='app_id'){form.value.app_id=data.app_id;status.value='App ID 已获取'}
  else if(data.candidates.length===1){form.value.app_secret=data.candidates[0].value;status.value='App Secret 已获取'}
  else candidates.value=data.candidates
})}
function selectSecret(zone){candidate.value=zone;const item=candidates.value.find(c=>c.label===zone);if(item)form.value.app_secret=item.value}
async function test(){await run('test',async()=>{const data=await call(SettingsAction.TEST,{...params(),album:props.target||undefined});if(!controller.signal.aborted)status.value=data.language?`目录连接成功 · ${data.language}`:'目录连接成功'})}
async function save(){await run('save',async()=>{const data=await call(SettingsAction.SAVE,params());if(!controller.signal.aborted){emit('saved',data);if(props.embedded){saved.value=data;form.value.app_secret='';form.value.token='';status.value='已保存'}else emit('close')}})}
defineExpose({busy,saved,save})
onMounted(load);onBeforeUnmount(()=>controller.abort())
</script>
<template>
  <component :is="embedded?'div':UiDialog" v-bind="embedded?{}:{modelValue:true,title:'Qobuz 设置',busy:!!busy}" @update:model-value="emit('close')">
    <slot name="header" :busy="!!busy"/>
    <form class="qd-settings" @submit.prevent="save">
      <label>App ID<div class="qd-field-row"><input v-model.trim="form.app_id" class="field" :disabled="!!busy" autocomplete="off" inputmode="numeric"/><button type="button" class="btn" :disabled="!!busy" title="获取 Web Player App ID" aria-label="获取 App ID" @click="discover('app_id')"><RefreshCw class="ic" :class="{spinning:busy==='app_id'}"/></button></div></label>
      <label v-if="!metadataOnly">App Secret<div class="qd-field-row"><input v-model.trim="form.app_secret" class="field" type="password" :placeholder="saved?.has_secret&&form.app_id===saved.app_id?'已保存，留空保留':'输入配套 App Secret'" autocomplete="new-password" :disabled="!!busy"/><button class="btn" type="button" :disabled="!!busy||!form.app_id" title="获取 App Secret 候选" aria-label="获取 App Secret" @click="discover('app_secret')"><RefreshCw class="ic" :class="{spinning:busy==='app_secret'}"/></button></div></label>
      <label v-if="!metadataOnly&&candidates.length">Secret 候选<UiSelect :model-value="candidate" :options="candidates.map(c=>({value:c.label,label:c.label}))" :disabled="!!busy" @update:model-value="selectSecret"/></label>
      <label>App Token<input v-model.trim="form.token" class="field" type="password" autocomplete="new-password" :placeholder="saved?.has_token?'已保存，留空保留':'手动填写 Token'" :disabled="!!busy"/></label>
      <label>代理<input v-model.trim="form.proxy" class="field" placeholder="socks5h://127.0.0.1:7891" autocomplete="off" :disabled="!!busy"/><span class="muted small">留空继承后端环境变量；支持 HTTP / HTTPS / SOCKS5 / SOCKS5H。</span></label>
      <div class="qd-setting-status"><span class="muted small" role="status">{{status}}</span><button class="btn" type="button" :disabled="!!busy||!form.app_id||!(form.token||saved?.has_token)" @click="test">{{busy==='test'?'测试中…':'测试连接'}}</button></div>
      <div class="qd-number-fields"><label>最大重试次数<input v-model.number="form.max_retries" class="field" type="number" min="0" max="10" step="1" :disabled="!!busy"/></label><label>重试间隔（秒）<input v-model.number="form.retry_delay" class="field" type="number" min="0" max="60" step="1" :disabled="!!busy"/></label></div>
      <p v-if="error" class="error-text" role="alert">{{error}}</p>
    </form>
    <template v-if="!embedded" #footer><button class="btn" :disabled="!!busy" @click="emit('close')">关闭</button><button class="btn primary" :disabled="!!busy||!saved" @click="save">{{busy==='save'?'保存中…':'保存'}}</button></template>
  </component>
</template>
<style scoped>
.qd-field-row{display:grid;grid-template-columns:minmax(0,1fr) 38px;gap:8px;align-items:center}.qd-field-row .btn{width:38px;height:38px;justify-content:center;padding:0}.qd-setting-status{display:flex;align-items:center;justify-content:space-between;gap:10px}.qd-setting-status span{overflow-wrap:anywhere}.qd-setting-status .btn{flex:none}.qd-number-fields{display:grid;grid-template-columns:1fr 1fr;gap:12px;padding-top:14px;border-top:1px solid var(--line)}.qd-settings p{margin:0}.spinning{animation:qd-spin 1s linear infinite}@keyframes qd-spin{to{transform:rotate(360deg)}}
@media(prefers-reduced-motion:reduce){.spinning{animation:none}}
</style>

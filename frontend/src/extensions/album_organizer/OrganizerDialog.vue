<script setup>
import UiProgress from '../../shared/ui/UiProgress.vue'
import {ID} from './index.js'
import {SettingsAction} from '../extension-contracts.js'
import {MetadataAction} from '../shared/catalog/contracts.js'
import UiSelect from '../../shared/ui/UiSelect.vue'
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import {Settings2,Search,Plus,Trash2,ArrowUp,ArrowDown} from 'lucide-vue-next'
import UiDialog from '../../shared/ui/UiDialog.vue'
import MetadataPanel from '../shared/catalog/MetadataPanel.vue'
import MusicLibraryPicker from '../../features/settings/components/MusicLibraryPicker.vue'
import {dispatch} from '../dispatch.js'
const metadataFooter=ref(null)
const props=defineProps({context:{type:Object,required:true}})
const emit=defineEmits(['close'])
const scan=ref(null),destination=ref(null),edits=ref({}),plan=ref(null),job=ref(null),busy=ref(false),error=ref('')
const settingsOpen=ref(false),rules=ref([]),settingsError=ref('')
const metadataGroup=ref(null),metadataBusy=ref(false)
const controller=new AbortController();let timer=null
const call=(action,params={},signal=controller.signal)=>dispatch(ID,action,params,signal)
const running=computed(()=>job.value?.state==='running')
const count=computed(()=>scan.value?.groups.reduce((sum,g)=>sum+g.count,0)||0)
const unresolved=computed(()=>scan.value?.groups.filter(g=>!edits.value[g.id]?.year||!edits.value[g.id]?.source).length||0)
const rows=computed(()=>Object.fromEntries((plan.value?.groups||[]).map(g=>[g.id,g])))
const valid=()=>!controller.signal.aborted
function invalidate(){plan.value=null}
async function run(fn){if(busy.value||!valid())return;busy.value=true;error.value='';try{await fn()}catch(e){if(valid())error.value=e.message}finally{if(valid())busy.value=false}}
async function load(){await run(async()=>{const data=await call('scan',props.context);if(!valid())return;scan.value=data;destination.value=data.destination;edits.value=Object.fromEntries(data.groups.map(g=>[g.id,{year:g.year,source:g.source,folder:''}]));plan.value=null;job.value=null;await makePreview()})}
async function makePreview(){const data=await call('preview',{scanId:scan.value.id,destination:destination.value,edits:edits.value});if(valid())plan.value=data}
function preview(){return run(makePreview)}
function changeDestination(value){destination.value=value;invalidate()}
function update(g,key,value){edits.value[g.id][key]=value;if(key!=='folder')edits.value[g.id].folder='';invalidate()}
function poll(){clearTimeout(timer);if(!valid()||!running.value)return;timer=setTimeout(async()=>{try{const data=await call('report');if(!valid())return;job.value=data;error.value=''}catch(e){if(valid())error.value=e.message}finally{poll()}},900)}
async function execute(){if(!plan.value?.ready||running.value)return;await run(async()=>{const data=await call('execute',{planId:plan.value.id});if(!valid())return;job.value=data;plan.value=null;poll()})}
async function initial(){try{const data=await call('report');if(!valid())return;if(data?.state==='running'){job.value=data;poll();return}}catch(e){if(valid())error.value=e.message}await load()}
async function openSettings(){await run(async()=>{const data=await call(SettingsAction.GET);if(!valid())return;rules.value=data.rules;settingsError.value='';settingsOpen.value=true})}
function addRule(){rules.value.push({tag:'',op:'equals',value:'',source:''})}
function moveRule(index,delta){const other=index+delta;if(other<0||other>=rules.value.length)return;[rules.value[index],rules.value[other]]=[rules.value[other],rules.value[index]]}
async function saveRules(){if(busy.value)return;busy.value=true;settingsError.value='';try{await call(SettingsAction.SAVE,{rules:rules.value});if(!valid())return;settingsOpen.value=false;scan.value=null;plan.value=null} catch(e){if(valid())settingsError.value=e.message;return}finally{if(valid())busy.value=false}await load()}
function openMetadata(g){metadataBusy.value=false;metadataGroup.value=g}
function closeMetadata(){metadataGroup.value=null;metadataBusy.value=false}
function acceptYear(year){if(metadataGroup.value){update(metadataGroup.value,'year',year);closeMetadata()}}
onMounted(initial);onBeforeUnmount(()=>{clearTimeout(timer);controller.abort()})
</script>
<template>
  <div class="organizer">
    <template v-if="job">
      <div class="org-status"><strong>{{running?'正在整理':job.state==='completed'?'整理完成':'整理已停止'}}</strong><span class="muted">{{job.completed}} / {{job.total}} 张专辑</span></div>
      <UiProgress :value="job.completed" :max="job.total||1"/>
      <p v-if="job.current" class="muted small">{{job.current}}</p><p v-if="job.error" class="error-text" role="alert">{{job.error}}</p>
      <div v-for="result in job.results" :key="result.folder" class="org-card"><strong>{{result.folder}}</strong><span class="muted small">移动 {{result.tracks}} 首 · {{result.moved}} 个文件 · 复制 {{result.copied}} 个封面</span></div>
      <div class="org-actions"><button class="btn" v-if="!running" :disabled="busy" @click="load">重新扫描</button><button class="btn" @click="emit('close')">关闭</button></div>
    </template>
    <template v-else>
      <div class="org-status"><span class="muted small">{{context.name||context.path||'音乐库'}}</span><button class="btn" :disabled="busy" @click="openSettings"><Settings2 class="ic"/>来源规则</button></div>
      <template v-if="scan">
        <label>目标目录<MusicLibraryPicker :model-value="destination" :libraries="scan.libraries" :disabled="busy" @update:model-value="changeDestination"/></label>
        <div class="org-summary"><div><small>专辑</small><strong>{{scan.groups.length}}</strong></div><div><small>FLAC 文件</small><strong>{{count}}</strong></div><div><small>待确认</small><strong>{{unresolved}}</strong></div></div>
        <p v-for="message in (plan?.errors||scan.errors)" :key="message" class="error-text small">{{message}}</p>
        <p v-if="!scan.groups.length" class="muted">没有找到 FLAC 文件</p>
        <article v-for="g in scan.groups" :key="g.id" class="org-card">
          <div class="org-status"><strong>{{g.artist}} — {{g.album}}</strong><span class="muted small">{{g.count}} 首 · FLAC {{g.spec}}</span></div><small class="muted org-path">{{g.base}}</small>
          <div class="org-fields"><label>来源<input class="field" :value="edits[g.id].source" :disabled="busy" placeholder="来源" @input="update(g,'source',$event.target.value)"/></label><label>年份<input class="field" :value="edits[g.id].year" :disabled="busy" maxlength="4" inputmode="numeric" placeholder="YYYY" @input="update(g,'year',$event.target.value)"/></label><button class="icon-btn org-lookup" type="button" title="获取在线元数据" aria-label="获取在线元数据" :disabled="busy" @click="openMetadata(g)"><Search class="ic"/></button></div>
          <label>目标目录名<input class="field" :value="edits[g.id].folder" :placeholder="rows[g.id]?.folder||'按标签自动生成'" :disabled="busy" @input="update(g,'folder',$event.target.value)"/></label>
          <small v-for="warning in g.warnings" :key="warning" class="muted">{{warning}}</small><p v-if="rows[g.id]?.error" class="error-text small">{{rows[g.id].error}}</p>
          <details v-if="rows[g.id]?.files?.length"><summary>查看整理结果 · {{rows[g.id].files.length}} 个文件</summary><div class="org-files"><div v-for="f in rows[g.id].files" :key="f.rel+'>'+f.target"><small class="muted">{{f.unchanged?'无需移动':f.copy?'复制':'移动'}} · {{f.rel}}</small><span>→ {{f.target}}</span></div></div></details>
        </article>
        <div v-if="plan" class="org-destination muted small">{{plan.sourcePath}} → {{plan.targetPath}}</div>
      </template>
      <p v-if="busy" class="muted" role="status">正在处理…</p>
      <div class="org-actions"><button class="btn" :disabled="busy" @click="emit('close')">取消</button><button v-if="scan" class="btn" :disabled="busy||!scan.groups.length" @click="preview">预览整理结果</button><button v-if="scan" class="btn primary" :disabled="busy||!plan?.ready" @click="execute">确认整理</button><button v-else class="btn" :disabled="busy" @click="load">重新扫描</button></div>
    </template>
    <p v-if="error" class="error-text" role="alert">{{error}}</p>
  </div>
  <UiDialog :model-value="settingsOpen" :busy="busy" title="来源规则" dialog-class="organizer-dialog" @update:model-value="settingsOpen=false">
    <div class="organizer"><p class="muted small">来源规则按顺序匹配，使用第一条命中的规则。</p>
      <div v-for="(rule,i) in rules" :key="i" class="org-card"><div class="org-status"><strong>规则 {{i+1}}</strong><div class="org-inline"><button class="icon-btn" title="上移" :disabled="busy||i===0" @click="moveRule(i,-1)"><ArrowUp class="ic"/></button><button class="icon-btn" title="下移" :disabled="busy||i===rules.length-1" @click="moveRule(i,1)"><ArrowDown class="ic"/></button><button class="icon-btn" title="删除" :disabled="busy" @click="rules.splice(i,1)"><Trash2 class="ic"/></button></div></div><div class="org-rule-fields"><label>标签<input v-model="rule.tag" class="field" placeholder="COMMENT" :disabled="busy"/></label><label>匹配方式<UiSelect v-model="rule.op" :disabled="busy" :options="[{value:'equals',label:'Equals'},{value:'starts_with',label:'Starts with'},{value:'contains',label:'Contains'},{value:'url_host',label:'URL Host'}]" aria-label="匹配方式"/></label><label>匹配值<input v-model="rule.value" class="field" :disabled="busy"/></label><label>来源标记<input v-model="rule.source" class="field" placeholder="mora" :disabled="busy"/></label></div></div>
      <div class="org-inline"><button class="btn" :disabled="busy" @click="addRule"><Plus class="ic"/>添加规则</button></div><p v-if="settingsError" class="error-text">{{settingsError}}</p>
    </div><template #footer><button class="btn" :disabled="busy" @click="settingsOpen=false">取消</button><button class="btn primary" :disabled="busy" @click="saveRules">保存</button></template>
  </UiDialog>
  <UiDialog :model-value="!!metadataGroup" :busy="metadataBusy" title="获取在线元数据" dialog-class="organizer-dialog bounded-confirm-dialog" @update:model-value="closeMetadata">
    <MetadataPanel :request="call" v-if="metadataGroup" :key="metadataGroup.id" :context="{scanId:scan.id,groupId:metadataGroup.id,source:edits[metadataGroup.id].source}" select-year :footer-actions="metadataFooter" @busy="metadataBusy=$event" @year="acceptYear" @close="closeMetadata"/>
    <template #footer><div ref="metadataFooter" style="display:contents"/></template>
  </UiDialog>
</template>
<style scoped src="../shared/catalog/organizer.css"></style>

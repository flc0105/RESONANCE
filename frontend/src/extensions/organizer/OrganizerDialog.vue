<script setup>
import {ref,computed,onMounted,onBeforeUnmount,nextTick} from 'vue'
import {Settings2,Search,Plus,Trash2,ArrowUp,ArrowDown,Download} from 'lucide-vue-next'
import UiDialog from '../../components/ui/UiDialog.vue'
import UiToast from '../../components/ui/UiToast.vue'
import MusicLibraryPicker from '../../components/MusicLibraryPicker.vue'
import {dispatch} from '../dispatch.js'
const props=defineProps({context:{type:Object,required:true}})
const emit=defineEmits(['close'])
const scan=ref(null),destination=ref(null),edits=ref({}),plan=ref(null),job=ref(null),busy=ref(false),error=ref('')
const settingsOpen=ref(false),rules=ref([]),defaults=ref([]),settingsError=ref('')
const moraGroup=ref(null),keyword=ref(''),url=ref(''),candidates=ref([]),metadata=ref(null),moraError=ref(''),moraBusy=ref(false)
const moraTop=ref(null),notice=ref(''),noticeError=ref(false)
const controller=new AbortController();let timer=null,noticeTimer=null
const call=(action,params={})=>dispatch('organizer',action,params,controller.signal)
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
async function initial(){try{const data=await call('report');if(!valid())return;if(data&&(data.state==='running'||(data.scope?.rootId===props.context.rootId&&data.scope?.path===props.context.path))){job.value=data;poll();return}}catch(e){if(valid())error.value=e.message}await load()}
async function openSettings(){await run(async()=>{const data=await call('settings.get');if(!valid())return;rules.value=data.rules;defaults.value=data.defaults;settingsError.value='';settingsOpen.value=true})}
function resetRules(){rules.value=defaults.value.map(rule=>({...rule}))}
function addRule(){rules.value.push({tag:'',op:'equals',value:'',source:''})}
function moveRule(index,delta){const other=index+delta;if(other<0||other>=rules.value.length)return;[rules.value[index],rules.value[other]]=[rules.value[other],rules.value[index]]}
async function saveRules(){if(busy.value)return;busy.value=true;settingsError.value='';try{await call('settings.save',{rules:rules.value});if(!valid())return;settingsOpen.value=false;scan.value=null;plan.value=null} catch(e){if(valid())settingsError.value=e.message;return}finally{if(valid())busy.value=false}await load()}
function openMora(g){moraGroup.value=g;keyword.value=`${g.artist} ${g.album}`;url.value='';candidates.value=[];metadata.value=null;moraError.value='';dismissNotice()}
function dismissNotice(){clearTimeout(noticeTimer);notice.value=''}
async function showMoraNotice(message,isError=false){
  dismissNotice();noticeError.value=isError;notice.value=message
  await nextTick();moraTop.value?.closest('dialog')?.scrollTo({top:0})
  if(valid())noticeTimer=setTimeout(dismissNotice,3000)
}
function closeMora(){if(!moraBusy.value){moraGroup.value=null;dismissNotice()}}
async function moraRequest(action,params){if(moraBusy.value||!moraGroup.value)return;moraBusy.value=true;moraError.value='';try{return await call(action,{scanId:scan.value.id,groupId:moraGroup.value.id,...params})}catch(e){if(valid())moraError.value=e.message;return null}finally{if(valid())moraBusy.value=false}}
async function searchMora(){
  if(moraBusy.value||!keyword.value.trim())return
  dismissNotice();candidates.value=[];metadata.value=null
  const data=await moraRequest('mora.search',{keyword:keyword.value})
  if(!valid())return
  if(data){candidates.value=data;if(!data.length)moraError.value='没有找到商品，请更换关键词或输入商品链接';await showMoraNotice(data.length?`找到 ${data.length} 个商品`:moraError.value,!data.length)}
  else if(moraError.value)await showMoraNotice(moraError.value,true)
}
async function fetchMora(value){
  if(moraBusy.value||!value.trim())return
  dismissNotice();metadata.value=null;url.value=value
  const data=await moraRequest('mora.metadata',{url:value})
  if(!valid())return
  if(data){metadata.value=data;await showMoraNotice('已获取 mora 元数据')}
  else if(moraError.value)await showMoraNotice(moraError.value,true)
}
function downloadMetadata(){
  if(!metadata.value?.rawJsonp)return
  const objectUrl=URL.createObjectURL(new Blob([metadata.value.rawJsonp],{type:'application/octet-stream'}))
  const link=document.createElement('a');link.href=objectUrl;link.download='packageMeta.jsonp';
  (moraTop.value||document.body).appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(objectUrl),1000)
}
function moraSpec(item){return [Number(item.bits)>0?`${item.bits} bit`:'位深未知',Number(item.rate)>0?`${item.rate} Hz`:'采样率未知'].join(' / ')}
const candidateYear=computed(()=>{const value=String(metadata.value?.date||'');return /^\d{4}/.test(value)&&value.slice(0,4)!=='0000'?value.slice(0,4):''})
function acceptMora(){if(!moraGroup.value||!candidateYear.value)return;update(moraGroup.value,'year',candidateYear.value);closeMora()}
onMounted(initial);onBeforeUnmount(()=>{clearTimeout(timer);dismissNotice();controller.abort()})
</script>
<template>
  <div class="organizer">
    <template v-if="job">
      <div class="org-status"><strong>{{running?'正在整理':job.state==='completed'?'整理完成':'整理已停止'}}</strong><span class="muted">{{job.completed}} / {{job.total}} 张专辑</span></div>
      <progress :value="job.completed" :max="job.total||1"/>
      <p v-if="job.current" class="muted small">{{job.current}}</p><p v-if="job.error" class="error-text" role="alert">{{job.error}}</p>
      <div v-for="result in job.results" :key="result.folder" class="org-card"><strong>{{result.folder}}</strong><span class="muted small">移动 {{result.tracks}} 首 · {{result.moved}} 个文件 · 复制 {{result.copied}} 个封面</span></div>
      <div class="org-actions"><button class="btn" v-if="!running" :disabled="busy" @click="load">重新扫描</button><button class="btn" @click="emit('close')">关闭</button></div>
    </template>
    <template v-else>
      <div class="org-status"><span class="muted small">{{context.name||context.path||'音乐库'}}</span><button class="btn" :disabled="busy" @click="openSettings"><Settings2 class="ic"/>来源规则</button></div>
      <template v-if="scan">
        <label>目标目录<MusicLibraryPicker :model-value="destination" :roots="scan.roots" :disabled="busy" @update:model-value="changeDestination"/></label>
        <div class="org-summary"><div><small>专辑</small><strong>{{scan.groups.length}}</strong></div><div><small>FLAC 文件</small><strong>{{count}}</strong></div><div><small>待确认</small><strong>{{unresolved}}</strong></div></div>
        <p v-for="message in (plan?.errors||scan.errors)" :key="message" class="error-text small">{{message}}</p>
        <p v-if="!scan.groups.length" class="muted">没有找到 FLAC 文件</p>
        <article v-for="g in scan.groups" :key="g.id" class="org-card">
          <div class="org-status"><strong>{{g.artist}} — {{g.album}}</strong><span class="muted small">{{g.count}} 首 · FLAC {{g.spec}}</span></div><small class="muted org-path">{{g.base}}</small>
          <div class="org-fields"><label>来源<input class="field" :value="edits[g.id].source" :disabled="busy" placeholder="来源" @input="update(g,'source',$event.target.value)"/></label><label>年份<input class="field" :value="edits[g.id].year" :disabled="busy" maxlength="4" inputmode="numeric" placeholder="YYYY" @input="update(g,'year',$event.target.value)"/></label><button v-if="edits[g.id].source.toLowerCase()==='mora'" class="btn" :disabled="busy" @click="openMora(g)"><Search class="ic"/>查询 mora</button></div>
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
      <div v-for="(rule,i) in rules" :key="i" class="org-card"><div class="org-status"><strong>规则 {{i+1}}</strong><div class="org-inline"><button class="icon-btn" title="上移" :disabled="busy||i===0" @click="moveRule(i,-1)"><ArrowUp class="ic"/></button><button class="icon-btn" title="下移" :disabled="busy||i===rules.length-1" @click="moveRule(i,1)"><ArrowDown class="ic"/></button><button class="icon-btn" title="删除" :disabled="busy" @click="rules.splice(i,1)"><Trash2 class="ic"/></button></div></div><div class="org-rule-fields"><label>标签<input v-model="rule.tag" class="field" placeholder="COMMENT" :disabled="busy"/></label><label>匹配方式<select v-model="rule.op" class="field" :disabled="busy"><option value="equals">Equals</option><option value="starts_with">Starts with</option><option value="contains">Contains</option><option value="url_host">URL Host</option></select></label><label>匹配值<input v-model="rule.value" class="field" :disabled="busy"/></label><label>来源标记<input v-model="rule.source" class="field" placeholder="mora" :disabled="busy"/></label></div></div>
      <div class="org-inline"><button class="btn" :disabled="busy" @click="addRule"><Plus class="ic"/>添加规则</button><button class="btn" :disabled="busy" @click="resetRules">恢复默认规则</button></div><p v-if="settingsError" class="error-text">{{settingsError}}</p>
    </div><template #footer><button class="btn" :disabled="busy" @click="settingsOpen=false">取消</button><button class="btn primary" :disabled="busy" @click="saveRules">保存</button></template>
  </UiDialog>
  <UiDialog :model-value="!!moraGroup" :busy="moraBusy" title="mora 元数据" dialog-class="organizer-dialog" @update:model-value="closeMora">
    <div v-if="moraGroup" ref="moraTop" class="organizer"><strong>{{moraGroup.artist}} — {{moraGroup.album}}</strong>
      <div v-if="notice" class="org-toast"><UiToast :message="notice" :error="noticeError" @dismiss="dismissNotice"/></div>
      <div v-if="metadata" class="org-card"><div class="org-status"><strong>{{metadata.artist}} — {{metadata.title}}</strong><button v-if="metadata.rawJsonp" type="button" class="icon-btn" title="下载原始元数据 (JSONP)" aria-label="下载原始元数据 (JSONP)" @click="downloadMetadata"><Download class="ic"/></button></div><span>配信日期：{{metadata.date||'—'}}</span><small class="muted">Catalog：{{metadata.catalogs.join(' / ')||'—'}} · 匹配：{{metadata.catalogMatches.join(' / ')||'—'}}</small><small class="muted">曲目 ID 匹配 {{metadata.matchedTracks}} / {{metadata.localTracks}} · {{metadata.tracks}} 首 · {{moraSpec(metadata)}}</small><details><summary>曲目列表</summary><ol><li v-for="(title,i) in metadata.trackTitles" :key="i">{{title||'—'}}</li></ol></details></div>
      <div class="org-search"><input class="field" v-model="keyword" :disabled="moraBusy" placeholder="艺人、专辑名称" @keydown.enter.prevent="searchMora"/><button class="btn" :disabled="moraBusy||!keyword.trim()" @click="searchMora"><Search class="ic"/>搜索</button></div>
      <label>商品链接<div class="org-search"><input v-model="url" class="field" :disabled="moraBusy" placeholder="https://mora.jp/package/.../.../"/><button class="btn" :disabled="moraBusy||!url.trim()" @click="fetchMora(url)">获取</button></div></label>
      <p v-if="moraBusy" class="muted">正在查询…</p><p v-if="moraError" class="error-text">{{moraError}}</p>
      <div v-for="c in candidates" :key="c.url" class="org-card"><strong>{{c.title}} · {{c.artist}}</strong><small class="muted">{{c.catalog||'—'}} · {{c.tracks||'—'}} 首 · {{moraSpec(c)}}</small><div class="org-inline"><button class="btn" :disabled="moraBusy" @click="fetchMora(c.url)">查看元数据</button><a :href="c.url" target="_blank" rel="noopener noreferrer">商品页</a></div></div>
    </div><template #footer><button class="btn" :disabled="moraBusy" @click="closeMora">取消</button><button class="btn primary" :disabled="moraBusy||!candidateYear" @click="acceptMora">使用 {{candidateYear||'年份'}}</button></template>
  </UiDialog>
</template>
<style scoped>
:global(.ui-dialog.organizer-dialog){width:min(800px,calc(100vw - 24px));max-height:calc(100dvh - 32px);overflow:auto}.organizer{display:grid;gap:12px;min-width:0}.org-status,.org-inline,.org-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.org-status{justify-content:space-between}.org-status strong,.org-path,.org-card{overflow-wrap:anywhere}.org-summary{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}.org-summary>div{display:grid;gap:5px;background:var(--surface2);border:1px solid var(--line);border-radius:9px;padding:12px}.org-summary small{color:var(--muted)}.org-summary strong{font-size:23px}.org-card{display:grid;gap:9px;min-width:0;border:1px solid var(--line2);border-radius:10px;padding:12px}.org-fields{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,105px) auto;align-items:end;gap:8px}.org-rule-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}.org-search{display:flex;align-items:center;gap:8px;min-width:0}.org-search input{flex:1;min-width:0;width:0}.org-search button{flex:none}.org-files{display:grid;gap:8px;padding:8px 0;max-height:240px;overflow:auto}.org-files>div{display:grid;gap:3px;padding:6px 0;border-bottom:1px solid var(--line);font-size:12px}.org-actions{justify-content:flex-end;border-top:1px solid var(--line);padding-top:12px}.org-destination{overflow-wrap:anywhere}.org-card summary{cursor:pointer;color:var(--muted);font-size:12px}.org-card ol{padding-left:24px;font-size:12px}.organizer progress{width:100%;accent-color:var(--accent)}.org-inline a{color:var(--accent);font-size:12px}:global(.organizer-dialog .ui-dialog-footer>.btn),.organizer .field,.organizer .btn:not(.ml-picker-trigger){box-sizing:border-box;height:38px;min-height:38px}.organizer .btn{max-width:100%;white-space:nowrap}.org-fields>.btn{align-self:end}.org-search>.btn{align-self:center}.organizer .org-toast{position:fixed;inset:auto 16px 16px auto;z-index:300;max-width:min(420px,calc(100vw - 32px))}.org-toast :deep(.ui-toast){position:static;max-width:100%}@media(max-width:540px){.org-fields{grid-template-columns:minmax(0,1fr) minmax(0,100px)}.org-fields>.btn{grid-column:1/-1;justify-self:end}.org-rule-fields{grid-template-columns:1fr}.org-card{padding:10px}}
</style>

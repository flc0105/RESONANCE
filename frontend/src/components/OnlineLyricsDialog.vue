<script setup>
import {ref,computed,onBeforeUnmount} from 'vue'
import {Search,RefreshCw,ArrowLeft,Check,Download,Globe} from 'lucide-vue-next'
import UiDialog from './ui/UiDialog.vue'
import UiCheckbox from './ui/UiCheckbox.vue'
import {api,time} from '../api'
import {getWorkspace} from '../workspace'
const offline=!getWorkspace().online;const props=defineProps({track:{type:Object,required:true},hideTrigger:Boolean})
const emit=defineEmits(['apply'])
const open=ref(false),busy=ref(false),keyword=ref(''),results=ref([]),selected=ref(null),candidate=ref(null),context=ref(null),error=ref(''),message=ref(''),overwrite=ref(false),searched=ref(false)
let serial=0
const path=computed(()=>'/lyrics/'+encodeURIComponent(props.track.id))
const canSave=computed(()=>!!context.value?.directory&&(!context.value.existing||overwrite.value))
function resetPreview(){candidate.value=null;selected.value=null;overwrite.value=false;message.value=''}
async function run(fn){const n=++serial;busy.value=true;error.value='';try{await fn(()=>n===serial)}catch(e){if(n===serial)error.value=e.message||'请求失败'}finally{if(n===serial)busy.value=false}}
async function readContext(valid){try{const data=await api(path.value+'/online-context');if(valid())context.value=data;return data}catch(e){if(valid()){context.value=null;error.value=e.message}return null}}
async function start(){if(offline)return;open.value=true;results.value=[];searched.value=false;context.value=null;resetPreview();keyword.value=`${props.track.artist||''} - ${props.track.title||''}`;await run(async valid=>{const ctx=await readContext(valid);if(!valid())return;if(ctx)keyword.value=ctx.keyword;await find(valid)})}
async function find(valid){resetPreview();results.value=[];searched.value=false;const data=await api(path.value+'/search','POST',{keyword:keyword.value});if(valid()){results.value=data.items;searched.value=true}}
function search(){return run(find)}
function choose(item){resetPreview();selected.value=item;return run(async valid=>{const data=await api(path.value+'/preview','POST',{result:item});if(valid())candidate.value=data})}
function update(){resetPreview();return run(async valid=>{const data=await api(path.value+'/check-update','POST',{});if(!valid())return;if(data.state==='available'){candidate.value=data.preview;message.value=`发现更新：v${data.old_version} → v${data.new_version}`;await readContext(valid)}else message.value=data.state==='current'?`当前歌词已是最新版本（本地 v${data.old_version}，远端 v${data.new_version}）。`:data.message})}
function temporary(){if(!candidate.value||busy.value)return;emit('apply',candidate.value);open.value=false}
function save(){if(!candidate.value||!canSave.value)return;return run(async valid=>{const c=context.value;try{const data=await api(path.value+'/save','POST',{text:candidate.value.text,expected:c.existing,directory:c.directory,filename:c.filename});if(valid()){emit('apply',data);open.value=false}}catch(e){if(e.status===409&&valid()){overwrite.value=false;await readContext(valid)}throw e}})}
function back(){resetPreview();error.value=''}
defineExpose({start})
onBeforeUnmount(()=>{serial++})
</script>
<template><template v-if="!offline">
  <button v-if="!hideTrigger" type="button" class="btn online-lyrics-trigger" aria-label="在线搜索歌词" title="在线搜索歌词" @click="start"><Globe class="ic"/><span>在线搜索</span></button>
  <UiDialog v-model="open" title="在线歌词" :description="`${track.artist} · ${track.title}`" :busy="busy" dialog-class="online-lyrics-dialog">
    <div class="online-lyrics-content">
      <form class="online-lyrics-search" @submit.prevent="search">
        <input v-model="keyword" class="field" data-autofocus aria-label="搜索关键词" placeholder="ARTIST - TITLE" maxlength="500" :disabled="busy" required>
        <button class="btn primary" :disabled="busy||!keyword.trim()"><Search class="ic"/>搜索</button>
      </form>
      <div class="online-lyrics-tools"><small class="muted">网易云音乐 · 手动搜索</small><button type="button" class="btn" :disabled="busy" @click="update"><RefreshCw class="ic"/>检测本地歌词更新</button></div>
      <p v-if="error" class="error-text" role="alert">{{error}}</p>
      <p v-if="message" class="notice" role="status">{{message}}</p>
      <p v-if="busy" class="muted" role="status">正在请求在线歌词…</p>
      <template v-if="candidate">
        <div class="online-lyrics-preview-head"><button type="button" class="btn" :disabled="busy" @click="back"><ArrowLeft class="ic"/>返回结果</button><span class="pill">v{{candidate.metadata.version}}</span></div>
        <div class="online-lyrics-preview" tabindex="0"><pre>{{candidate.text}}</pre></div>
        <div class="online-lyrics-destination"><strong>保存至独立歌词目录</strong><code>{{context?.filename||'尚未读取本地文件名'}}</code><small class="muted">{{context?.directory||'请先在设置中配置可用的独立歌词目录。临时使用不需要目录。'}}</small><UiCheckbox v-if="context?.existing" class="online-lyrics-overwrite" v-model="overwrite" :disabled="busy">已存在同名歌词，确认覆盖</UiCheckbox></div>
      </template>
      <div v-else class="online-lyrics-results" aria-label="搜索结果">
        <button v-for="item in results" :key="item.id" type="button" class="online-lyrics-result" :disabled="busy" @click="choose(item)"><span><strong>{{item.title}}</strong><small>{{item.artist}} · {{item.album}}</small></span><small>{{time(item.duration)}}</small></button>
        <p v-if="searched&&!results.length&&!busy" class="empty-state">未找到结果，可修改搜索关键词。</p>
      </div>
    </div>
    <template #footer><button class="btn" type="button" :disabled="busy" @click="open=false">关闭</button><template v-if="candidate"><button type="button" class="btn" :disabled="busy" @click="temporary"><Check class="ic"/>仅本次使用</button><button type="button" class="btn primary" :disabled="busy||!canSave" @click="save"><Download class="ic"/>{{context?.existing?'覆盖并使用':'保存并使用'}}</button></template></template>
  </UiDialog>
</template></template>
<style>
.ui-dialog.online-lyrics-dialog{width:min(720px,calc(100vw - 28px))}
.online-lyrics-content{display:grid;gap:12px;min-width:0}
.online-lyrics-search{display:flex!important;gap:8px;align-items:center}
.online-lyrics-search .field{flex:1;min-width:0}
.online-lyrics-search .btn,.online-lyrics-tools .btn{flex:none;white-space:nowrap}
.online-lyrics-tools,.online-lyrics-preview-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.online-lyrics-results,.online-lyrics-preview{border:1px solid var(--line);border-radius:9px;max-height:min(39vh,350px);overflow:auto;overscroll-behavior:contain;background:var(--surface2)}
.online-lyrics-result{display:flex;gap:12px;align-items:center;justify-content:space-between;padding:12px;width:100%;text-align:left;background:transparent;color:var(--text);border:0;border-bottom:1px solid var(--line);cursor:pointer;font:inherit}
.online-lyrics-result:last-child{border-bottom:0}.online-lyrics-result:hover,.online-lyrics-result:focus-visible{background:var(--surface);outline-offset:-2px}
.online-lyrics-result>span{display:grid;gap:4px;min-width:0}.online-lyrics-result strong,.online-lyrics-result small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.online-lyrics-result small{color:var(--muted);font-size:12px}.online-lyrics-result>small{flex:none;font-variant-numeric:tabular-nums}
.online-lyrics-preview pre{white-space:pre-wrap;overflow-wrap:anywhere;margin:0;padding:14px;font:12px/1.7 ui-monospace,SFMono-Regular,monospace;color:var(--text)}
.online-lyrics-destination{display:grid;gap:5px;font-size:13px;overflow-wrap:anywhere}.online-lyrics-destination code{font-size:12px;color:var(--accent)}
.online-lyrics-destination .online-lyrics-overwrite{display:flex;align-items:center;gap:8px;margin-top:7px}
.online-lyrics-trigger{white-space:nowrap;flex:none}.lyric-header-actions{display:flex;gap:12px;align-items:center;justify-content:flex-end;flex-wrap:wrap}
@media(max-width:540px){.live-app .playback-panel .lyric-header{grid-template-columns:1fr;gap:6px}.lyric-header-actions{justify-content:flex-start}.online-lyrics-tools .btn,.online-lyrics-trigger{font-size:11px}.lyric-header-actions{gap:6px}.online-lyrics-search .btn{padding-inline:9px}.online-lyrics-preview,.online-lyrics-results{max-height:34dvh}}
</style>

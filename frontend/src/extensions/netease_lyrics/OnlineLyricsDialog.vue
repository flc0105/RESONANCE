<script setup>
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import {Search,RefreshCw,ArrowLeft,Check,Download} from 'lucide-vue-next'
import UiDialog from '../../shared/ui/UiDialog.vue'
import UiCheckbox from '../../shared/ui/UiCheckbox.vue'
import {time} from '../../shared/format/media.js'
import {dispatch} from '../dispatch.js'
import {ID} from './index.js'
const props=defineProps({context:{type:Object,required:true}})
const emit=defineEmits(['result','close'])
const track=props.context
const controller=new AbortController()
const busy=ref(false),keyword=ref(''),results=ref([]),selected=ref(null),candidate=ref(null),context=ref(null),error=ref(''),message=ref(''),overwrite=ref(false),searched=ref(false)
let serial=0
const call=(action,params={})=>dispatch(ID,action,{...params,trackId:track.trackId},controller.signal)
const canSave=computed(()=>!!context.value?.directory&&(!context.value.existing||overwrite.value))
function resetPreview(){candidate.value=null;selected.value=null;overwrite.value=false;message.value=''}
async function run(fn){const n=++serial;busy.value=true;error.value='';try{await fn(()=>n===serial)}catch(e){if(n===serial)error.value=e.message||'请求失败'}finally{if(n===serial)busy.value=false}}
async function readContext(valid){try{const data=await call('online-context');if(valid())context.value=data;return data}catch(e){if(valid()){context.value=null;error.value=e.message}return null}}
async function start(){results.value=[];searched.value=false;context.value=null;resetPreview();keyword.value=`${track.artist||''} - ${track.title||''}`;await run(async valid=>{const ctx=await readContext(valid);if(!valid())return;if(ctx)keyword.value=ctx.keyword;await find(valid)})}
async function find(valid){resetPreview();results.value=[];searched.value=false;const data=await call('search',{keyword:keyword.value});if(valid()){results.value=data.items;searched.value=true}}
function search(){return run(find)}
function choose(item){resetPreview();selected.value=item;return run(async valid=>{const data=await call('preview',{result:item});if(valid())candidate.value=data})}
function update(){resetPreview();return run(async valid=>{const data=await call('check-update',{});if(!valid())return;if(data.state==='available'){candidate.value=data.preview;message.value=`发现更新：v${data.old_version} → v${data.new_version}`;await readContext(valid)}else message.value=data.state==='current'?`当前歌词已是最新版本（本地 v${data.old_version}，远端 v${data.new_version}）。`:data.message})}
function temporary(){if(!candidate.value||busy.value)return;emit('result',{...candidate.value,sourceLabel:'在线歌词 · 临时使用'})}
function save(){if(!candidate.value||!canSave.value)return;return run(async valid=>{const c=context.value;try{const data=await call('save',{text:candidate.value.text,expected:c.existing,directory:c.directory,filename:c.filename});if(valid()){emit('result',data)}}catch(e){if(e.status===409&&valid()){overwrite.value=false;await readContext(valid)}throw e}})}
function back(){resetPreview();error.value=''}
onMounted(start)
onBeforeUnmount(()=>{serial++;controller.abort()})
</script>
<template>
  <UiDialog :model-value="true" title="在线歌词" :description="`${track.artist} · ${track.title}`" :busy="busy" dialog-class="online-lyrics-dialog" @update:model-value="value=>{if(!value)emit('close')}">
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
        <div class="online-lyrics-destination"><strong>保存至独立歌词目录</strong><code>{{context?.filename||'尚未读取本地文件名'}}</code><small class="muted">{{context?.directory||'保存歌词前，请在设置中配置独立歌词目录。'}}</small><UiCheckbox v-if="context?.existing" class="online-lyrics-overwrite" v-model="overwrite" :disabled="busy">已存在同名歌词，确认覆盖</UiCheckbox></div>
      </template>
      <div v-else class="online-lyrics-results" aria-label="搜索结果">
        <button v-for="item in results" :key="item.id" type="button" class="online-lyrics-result" :disabled="busy" @click="choose(item)"><span><strong>{{item.title}}</strong><small>{{item.artist}} · {{item.album}}</small></span><small>{{time(item.duration)}}</small></button>
        <p v-if="searched&&!results.length&&!busy" class="empty-state">未找到结果，可修改搜索关键词。</p>
      </div>
    </div>
    <template #footer><button class="btn" type="button" :disabled="busy" @click="emit('close')">关闭</button><template v-if="candidate"><button type="button" class="btn" :disabled="busy" @click="temporary"><Check class="ic"/>仅本次使用</button><button type="button" class="btn primary" :disabled="busy||!canSave" @click="save"><Download class="ic"/>{{context?.existing?'覆盖并使用':'保存并使用'}}</button></template></template>
  </UiDialog>
</template>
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
@media(max-width:540px){.online-lyrics-tools .btn{font-size:11px}.online-lyrics-search .btn{padding-inline:9px}.online-lyrics-preview,.online-lyrics-results{max-height:34dvh}}
</style>

<script setup>
import {ref,computed,onMounted,onBeforeUnmount,nextTick} from 'vue'
import {Search,Download} from 'lucide-vue-next'
import UiToast from '../../components/ui/UiToast.vue'
import {dispatch} from '../dispatch.js'
const props=defineProps({context:{type:Object,required:true},selectYear:Boolean})
const emit=defineEmits(['close','year','busy'])
const provider=ref(props.context.source&&props.context.source!=='mora'?'apple':'mora')
const local=ref(null),keyword=ref(''),url=ref(''),candidates=ref([]),metadata=ref(null),error=ref(''),busy=ref(false)
const top=ref(null),notice=ref(''),noticeError=ref(false)
const controller=new AbortController();let noticeTimer=null
const valid=()=>!controller.signal.aborted
const call=(action,params={})=>dispatch('organizer',action,{...props.context,...params},controller.signal)
const providerName=computed(()=>provider.value==='mora'?'mora':'Apple Music')
function dismissNotice(){clearTimeout(noticeTimer);notice.value=''}
async function showNotice(message,isError=false){
  dismissNotice();noticeError.value=isError;notice.value=message
  await nextTick();top.value?.closest('dialog')?.scrollTo({top:0})
  if(valid())noticeTimer=setTimeout(dismissNotice,3000)
}
async function request(action,params){
  if(busy.value||!valid())return null
  busy.value=true;emit('busy',true);error.value='';dismissNotice()
  try{return await call(action,params)}catch(e){if(valid()){error.value=e.message;await showNotice(error.value,true)}return null}finally{if(valid()){busy.value=false;emit('busy',false)}}
}
async function initial(){const data=await request('metadata.context',{});if(valid()&&data){local.value=data;keyword.value=`${data.artist} ${data.album}`}}
function switchProvider(value){if(busy.value||provider.value===value)return;provider.value=value;url.value='';metadata.value=null;candidates.value=[];error.value='';dismissNotice()}
async function search(){
  if(busy.value||!local.value||!keyword.value.trim())return
  candidates.value=[];metadata.value=null
  const data=await request('metadata.search',{provider:provider.value,keyword:keyword.value})
  if(!valid()||!data)return
  candidates.value=data
  if(!data.length)error.value='没有找到商品，请更换关键词或输入商品链接'
  await showNotice(data.length?`找到 ${data.length} 个商品`:error.value,!data.length)
}
async function fetchMetadata(value){
  if(busy.value||!local.value||!value.trim())return
  metadata.value=null;url.value=value
  const data=await request('metadata.fetch',{provider:provider.value,url:value})
  if(valid()&&data){metadata.value=data;await showNotice(`已获取 ${providerName.value} 元数据`)}
}
function downloadMetadata(){
  if(!metadata.value?.raw)return
  const objectUrl=URL.createObjectURL(new Blob([metadata.value.raw],{type:metadata.value.format==='json'?'application/json':'application/octet-stream'}))
  const link=document.createElement('a');link.href=objectUrl;link.download=metadata.value.filename;
  (top.value||document.body).appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(objectUrl),1000)
}
function moraSpec(item){return [Number(item.bits)>0?`${item.bits} bit`:'位深未知',Number(item.rate)>0?`${item.rate} Hz`:'采样率未知'].join(' / ')}
const candidateYear=computed(()=>{const value=String(metadata.value?.date||'');return /^\d{4}/.test(value)&&value.slice(0,4)!=='0000'?value.slice(0,4):''})
function acceptYear(){if(props.selectYear&&candidateYear.value)emit('year',candidateYear.value)}
onMounted(initial);onBeforeUnmount(()=>{dismissNotice();controller.abort()})
</script>
<template>
  <div ref="top" class="organizer">
    <strong v-if="local">{{local.artist}} — {{local.album}}</strong>
    <div class="org-inline"><button v-for="p in ['mora','apple']" :key="p" type="button" class="btn" :class="{primary:provider===p}" :aria-pressed="provider===p" :disabled="busy" @click="switchProvider(p)">{{p==='mora'?'mora':'Apple Music JP'}}</button></div>
    <div v-if="notice" class="org-toast"><UiToast :message="notice" :error="noticeError" @dismiss="dismissNotice"/></div>
    <div v-if="metadata" class="org-card">
      <div class="org-status"><strong>{{metadata.artist}} — {{metadata.title}}</strong><button v-if="metadata.raw" type="button" class="icon-btn" :title="`下载原始元数据 (${metadata.format.toUpperCase()})`" :aria-label="`下载原始元数据 (${metadata.format.toUpperCase()})`" @click="downloadMetadata"><Download class="ic"/></button></div>
      <span>{{provider==='mora'?'配信日期':'发行日期'}}：{{metadata.date||'—'}}</span>
      <template v-if="provider==='mora'"><small class="muted">Catalog：{{metadata.catalogs.join(' / ')||'—'}} · 匹配：{{metadata.catalogMatches.join(' / ')||'—'}}</small><small class="muted">曲目 ID 匹配 {{metadata.matchedTracks}} / {{metadata.localTracks}} · {{metadata.tracks}} 首 · {{moraSpec(metadata)}}</small></template>
      <small v-else class="muted">Album ID：{{metadata.catalogs.join(' / ')}} · {{metadata.tracks}} 首</small>
      <details><summary>曲目列表</summary><ol><li v-for="(title,i) in metadata.trackTitles" :key="i">{{title||'—'}}</li></ol></details>
      <details><summary>原始元数据</summary><pre class="org-raw">{{metadata.raw}}</pre></details>
    </div>
    <div class="org-search"><input class="field" v-model="keyword" :disabled="busy" placeholder="艺人、专辑名称" @keydown.enter.prevent="search"/><button class="btn" :disabled="busy||!local||!keyword.trim()" @click="search"><Search class="ic"/>搜索</button></div>
    <label>{{provider==='mora'?'商品链接':'专辑链接或 ID'}}<div class="org-search"><input v-model="url" class="field" :disabled="busy" :placeholder="provider==='mora'?'https://mora.jp/package/.../.../':'https://music.apple.com/jp/album/…'"/><button class="btn" :disabled="busy||!local||!url.trim()" @click="fetchMetadata(url)">获取</button></div></label>
    <p v-if="busy" class="muted">正在查询…</p><p v-if="error" class="error-text">{{error}}</p>
    <div v-for="c in candidates" :key="c.url" class="org-card"><strong>{{c.title}} · {{c.artist}}</strong><small class="muted">{{c.catalog||'—'}} · {{c.tracks||'—'}} 首 · {{provider==='mora'?moraSpec(c):c.date||'—'}}</small><div class="org-inline"><button class="btn" :disabled="busy" @click="fetchMetadata(c.url)">查看元数据</button><a :href="c.url" target="_blank" rel="noopener noreferrer">商品页</a></div></div>
    <div class="org-actions"><button class="btn" :disabled="busy" @click="emit('close')">{{selectYear?'取消':'关闭'}}</button><button v-if="selectYear" class="btn primary" :disabled="busy||!candidateYear" @click="acceptYear">使用 {{candidateYear||'年份'}}</button></div>
  </div>
</template>
<style scoped src="./organizer.css"></style>

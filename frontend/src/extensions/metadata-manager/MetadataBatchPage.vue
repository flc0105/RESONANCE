<script setup>
import {ref,computed,watch,onMounted,onBeforeUnmount,inject} from 'vue'
import {Search,Link2,List,RefreshCw,ChevronLeft,ChevronRight,Settings,X} from 'lucide-vue-next'
import {dispatch} from '../dispatch.js'
import {useExtensions} from '../host.js'
import {useLibrary} from '../../stores/library.js'
import Cover from '../../components/Cover.vue'
import UiCheckbox from '../../components/ui/UiCheckbox.vue'
import UiSelect from '../../components/ui/UiSelect.vue'
import UiDialog from '../../components/ui/UiDialog.vue'
const host=useExtensions(),library=useLibrary(),headerActions=inject('extensionPageActions',null)
const controller=new AbortController(),alive=()=>!controller.signal.aborted
const call=(action,params={})=>dispatch('metadata-manager','metadata.fill.'+action,params,controller.signal)
const providers=['apple','mora','qobuz'],providerNames={apple:'Apple Music',mora:'mora',qobuz:'Qobuz'}
const statusNames={cached:'已缓存',bound:'缺缓存',unbound:'未关联'}
const labels={description:'Description',release_date:'Release Date',copyright:'Copyright',genre:'Genre',record_label:'Record Label',release_type:'Release Type',composer:'Composer',lyricist:'Lyricist',arranger:'Arranger',producer:'Producer',isrc:'ISRC'}
const scopes=['album','track'],scopeNames={album:'Album',track:'Track'}
const rows=ref([]),roots=ref([]),profile=ref(null),selected=ref([]),loading=ref(false),error=ref('')
const tab=ref('cached'),keyword=ref(''),root=ref(''),source=ref(''),provider=ref(''),status=ref(''),page=ref(0),pageSize=25
const dialogs=ref(false),preparing=ref(false),running=ref(false),stop=ref(false),plans=ref([]),fields=ref({album:[],track:[]}),previewFields=ref({album:[],track:[]}),failures=ref([]),progress=ref({done:0,total:0,title:''}),completed=ref(null)
const busy=computed(()=>loading.value||preparing.value||running.value)
const cached=a=>providers.some(p=>a.status[p]==='cached'),bound=a=>providers.some(p=>a.status[p]!=='unbound')
const count=a=>a.counts.album+a.counts.track
const sum=(a,s)=>a.reduce((n,r)=>n+r.counts[s],0)
const tabs=computed(()=>[{id:'cached',label:'已缓存',n:rows.value.filter(cached).length},{id:'fillable',label:'可补全',n:rows.value.filter(a=>count(a)>0).length},{id:'bound',label:'已关联',n:rows.value.filter(bound).length},{id:'all',label:'全部专辑',n:rows.value.length}])
const rootNames=computed(()=>Object.fromEntries(roots.value.map(r=>[r.id,r.name])))
const rootOptions=computed(()=>[{value:'',label:'全部音乐库'},...roots.value.map(r=>({value:r.id,label:r.name}))])
const sourceOptions=computed(()=>[{value:'',label:'全部音源'},...Array.from(new Set(rows.value.map(a=>a.source).filter(Boolean))).sort().map(v=>({value:v,label:v}))])
const providerOptions=[{value:'',label:'全部平台'},...providers.map(p=>({value:p,label:providerNames[p]}))]
const statusOptions=[{value:'',label:'全部关联状态'},...Object.entries(statusNames).map(([value,label])=>({value,label}))]
const filtered=computed(()=>rows.value.filter(a=>{
  if(tab.value==='cached'&&!cached(a)||tab.value==='fillable'&&!count(a)||tab.value==='bound'&&!bound(a))return false
  if(root.value&&a.root!==root.value||source.value&&a.source!==source.value)return false
  const q=keyword.value.trim().toLocaleLowerCase()
  if(q&&!`${a.title||''} ${a.artist||''}`.toLocaleLowerCase().includes(q))return false
  if(provider.value)return status.value?a.status[provider.value]===status.value:a.status[provider.value]!=='unbound'
  return !status.value||providers.some(p=>a.status[p]===status.value)
}))
const pages=computed(()=>Math.max(1,Math.ceil(filtered.value.length/pageSize)))
const shown=computed(()=>filtered.value.slice(page.value*pageSize,(page.value+1)*pageSize))
const chosen=computed(()=>rows.value.filter(a=>selected.value.includes(a.albumId)))
const hiddenCount=computed(()=>chosen.value.filter(a=>!filtered.value.includes(a)).length)
const pageAll=computed(()=>shown.value.length>0&&shown.value.every(a=>selected.value.includes(a.albumId)))
const pageMixed=computed(()=>!pageAll.value&&shown.value.some(a=>selected.value.includes(a.albumId)))
watch([tab,keyword,root,source,provider,status],()=>{page.value=0})
watch(pages,n=>{page.value=Math.min(page.value,n-1)})
watch(()=>host.active?.value,(next,previous)=>{if(!next&&previous?.action?.extensionId==='metadata-manager'&&previous.action.id==='settings')reload()})
function toggle(ids,checked){const next=new Set(selected.value);for(const id of ids)checked?next.add(id):next.delete(id);selected.value=[...next]}
function clearFilters(){keyword.value='';root.value='';source.value='';provider.value='';status.value=''}
async function reload(initial=false){
  if(loading.value||!alive())return
  loading.value=true;error.value=''
  try{const data=await call('list');if(!alive())return;rows.value=data.albums;roots.value=data.roots;profile.value=data.profile
    selected.value=initial?rows.value.filter(a=>count(a)>0).map(a=>a.albumId):selected.value.filter(id=>rows.value.some(a=>a.albumId===id))
  }catch(e){if(alive())error.value=e.message}finally{if(alive())loading.value=false}
}
function association(a,p){
  if(busy.value||dialogs.value)return
  const action=host.actions('album.meta.identifiers')[0]
  if(action)host.open(action,{albumId:a.albumId,field:'identifiers',name:a.title,source:a.source,initialProvider:p},async()=>{if(alive())await reload()})
}
function settings(){const action=host.actions('extension.settings').find(a=>a.extensionId==='metadata-manager');if(action)host.open(action,{})}
function copyFields(v){return Object.fromEntries(scopes.map(s=>[s,[...v[s]]]))}
function fieldName(s,k){return labels[k]||k}
const planned=computed(()=>plans.value.map(p=>{const visible=p.writes.filter(w=>fields.value[w.scope].includes(w.field));return {...p,visible,groups:groupWrites(visible)}}))
const activePlans=computed(()=>planned.value.filter(p=>p.visible.length))
const previewCounts=computed(()=>Object.fromEntries(scopes.map(s=>[s,planned.value.reduce((n,p)=>n+p.visible.filter(w=>w.scope===s).length,0)])))
const totalWrites=computed(()=>previewCounts.value.album+previewCounts.value.track)
const skipped=computed(()=>{const out={};for(const p of plans.value)for(const [k,n] of Object.entries(p.skipped||{}))out[k]=(out[k]||0)+n;return out})
function fieldCount(scope,key){return plans.value.reduce((n,p)=>n+p.writes.filter(w=>w.scope===scope&&w.field===key).length,0)}
function toggleField(s,k,checked){const next=new Set(fields.value[s]);checked?next.add(k):next.delete(k);fields.value={...fields.value,[s]:[...next]}}
function toggleScope(s,checked){fields.value={...fields.value,[s]:checked?[...previewFields.value[s]]:[]}}
async function preview(items=chosen.value){
  if(busy.value||!items.length||!profile.value)return
  const targets=[...items];previewFields.value=Object.fromEntries(scopes.map(s=>[s,Object.keys(profile.value[s])]))
  fields.value=copyFields(previewFields.value);plans.value=[];failures.value=[];completed.value=null;stop.value=false
  progress.value={done:0,total:targets.length,title:''};dialogs.value=true;preparing.value=true
  try{for(const a of targets){if(!alive()||stop.value)break;progress.value.title=a.title
    try{const p=await call('preview',{albumId:a.albumId,fields:previewFields.value});if(alive())plans.value=[...plans.value,p]}
    catch(e){if(alive())failures.value=[...failures.value,{title:a.title,message:e.message}]}
    if(alive())progress.value.done++
  }}finally{if(alive())preparing.value=false}
}
async function execute(){
  if(busy.value||!totalWrites.value||completed.value)return
  const targets=activePlans.value.map(p=>({albumId:p.albumId,title:p.title,signature:p.signature,fields:p.fields})),applyFields=copyFields(fields.value)
  stop.value=false;running.value=true;progress.value={done:0,total:targets.length,title:''}
  const result={album:0,track:0,albums:0,failed:0,stopped:false}
  try{for(const p of targets){if(!alive()||stop.value)break;progress.value.title=p.title
    try{const response=await call('apply',{albumId:p.albumId,signature:p.signature,fields:p.fields,applyFields});if(alive()){result.album+=response.counts.album;result.track+=response.counts.track;result.albums++;library.revision++}}
    catch(e){if(alive()){result.failed++;failures.value=[...failures.value,{title:p.title,message:e.message}]}}
    if(alive())progress.value.done++
  }}finally{if(alive()){result.stopped=stop.value;completed.value=result;running.value=false;await reload()}}
}
function closePreview(){if(!preparing.value&&!running.value)dialogs.value=false}
function displayValue(value){return Array.isArray(value)?value.join('、'):value}
// Group only the presentation of the selected writes; the signed plan is unchanged.
function groupWrites(writes){
  const album=[],discs=new Map(),tracks=new Map()
  for(const w of writes){
    if(w.scope==='album'){album.push(w);continue}
    const disc=w.disc||1
    if(!discs.has(disc))discs.set(disc,{disc,tracks:[],count:0})
    const group=discs.get(disc)
    if(!tracks.has(w.trackId)){
      const track={id:w.trackId,number:w.track,title:w.title,writes:[]}
      tracks.set(w.trackId,track);group.tracks.push(track)
    }
    tracks.get(w.trackId).writes.push(w);group.count++
  }
  return {album,discs:[...discs.values()],trackCount:tracks.size,writeCount:writes.length-album.length}
}
onMounted(()=>reload(true));onBeforeUnmount(()=>{stop.value=true;controller.abort()})
</script>
<template>
  <Teleport v-if="headerActions" :to="headerActions"><div class="batch-inline"><button class="btn" :disabled="busy" @click="settings"><Settings class="ic"/>来源获取规范</button><button class="icon-btn" title="刷新列表" aria-label="刷新列表" :disabled="busy" @click="reload()"><RefreshCw class="ic"/></button></div></Teleport>
  <div class="batch-page">
    <p class="muted batch-intro">利用已关联商品的缓存补全缺失字段，不联网、不覆盖已有元数据。</p>
    <div class="batch-stats"><div><small>已缓存专辑</small><strong>{{tabs[0].n}}</strong></div><div><small>可补全专辑</small><strong>{{tabs[1].n}}</strong></div><div><small>Album 可补全</small><strong>{{sum(rows,'album')}}</strong></div><div><small>Track 可补全</small><strong>{{sum(rows,'track')}}</strong></div></div>
    <div class="batch-inline batch-tabs" role="group" aria-label="专辑范围"><button v-for="t in tabs" :key="t.id" class="btn" :class="{primary:tab===t.id}" :aria-pressed="tab===t.id" :disabled="busy" @click="tab=t.id">{{t.label}} · {{t.n}}</button></div>
    <div class="batch-filters"><label class="batch-search"><Search class="ic"/><input v-model="keyword" class="field" placeholder="搜索专辑、艺术家" :disabled="busy" aria-label="搜索专辑、艺术家"/></label><UiSelect v-model="root" :options="rootOptions" :disabled="busy" aria-label="音乐库"/><UiSelect v-model="source" :options="sourceOptions" :disabled="busy" aria-label="音源"/><UiSelect v-model="provider" :options="providerOptions" :disabled="busy" aria-label="平台"/><UiSelect v-model="status" :options="statusOptions" :disabled="busy" aria-label="关联状态"/><button class="icon-btn" title="清除筛选" aria-label="清除筛选" :disabled="busy" @click="clearFilters"><X class="ic"/></button></div>
    <div class="batch-inline batch-select"><button class="btn" :disabled="busy||!filtered.length" @click="toggle(filtered.map(a=>a.albumId),true)">选择全部筛选结果</button><button class="btn" :disabled="busy||!selected.length" @click="selected=[]">取消全选</button><span class="muted">已选 {{chosen.length}} 张<span v-if="hiddenCount">（{{hiddenCount}} 张不在当前筛选）</span></span></div>
    <p v-if="error" class="error-text" role="alert">{{error}}</p><p v-if="loading" class="muted" role="status">正在检查已关联商品及缓存…</p>
    <div class="batch-table"><table><thead><tr><th><UiCheckbox :model-value="pageAll" :indeterminate="pageMixed" :disabled="busy||!shown.length" aria-label="选择本页" @update:model-value="v=>toggle(shown.map(a=>a.albumId),v)"/></th><th>专辑</th><th v-for="p in providers" :key="p">{{providerNames[p]}}</th><th>Album 缺失</th><th>Track 缺失</th><th>可补全</th><th>操作</th></tr></thead><tbody>
      <tr v-for="a in shown" :key="a.albumId" :class="{selected:selected.includes(a.albumId)}"><td><UiCheckbox :model-value="selected.includes(a.albumId)" :disabled="busy" :aria-label="`选择 ${a.title}`" @update:model-value="v=>toggle([a.albumId],v)"/></td><td><div class="batch-album"><Cover :cover="a.cover||''"/><div><strong :title="a.title">{{a.title||'—'}}</strong><small :title="a.artist">{{a.artist}} · {{a.tracks}} 首 · {{rootNames[a.root]||a.root}}<span v-if="a.source"> · {{a.source}}</span></small></div></div></td><td v-for="p in providers" :key="p"><button class="batch-status" :class="a.status[p]" :disabled="busy" :title="`${providerNames[p]}：${statusNames[a.status[p]]}${a.links[p]?' · '+a.links[p]:''}`" @click="association(a,p)"><i/>{{statusNames[a.status[p]]}}</button></td><td class="batch-num">{{a.missing.album}}</td><td class="batch-num">{{a.missing.track}}</td><td class="batch-num batch-fillable">{{count(a)||'—'}}</td><td><div class="batch-inline"><button class="icon-btn" title="查看字段明细" :aria-label="`查看 ${a.title} 字段明细`" :disabled="busy" @click="preview([a])"><List class="ic"/></button><button class="icon-btn" title="平台商品关联" :aria-label="`关联 ${a.title}`" :disabled="busy" @click="association(a)"><Link2 class="ic"/></button></div></td></tr>
      <tr v-if="!shown.length&&!loading"><td colspan="9" class="batch-empty muted">没有符合条件的专辑</td></tr>
    </tbody></table></div>
    <div class="batch-inline batch-pagination"><small class="muted">{{filtered.length}} 张专辑<span v-if="shown.length"> · {{page*pageSize+1}}–{{page*pageSize+shown.length}}</span></small><div class="batch-inline"><button class="icon-btn" title="上一页" aria-label="上一页" :disabled="busy||page===0" @click="page--"><ChevronLeft class="ic"/></button><small>{{page+1}} / {{pages}}</small><button class="icon-btn" title="下一页" aria-label="下一页" :disabled="busy||page>=pages-1" @click="page++"><ChevronRight class="ic"/></button></div></div>
    <p class="muted batch-note">已保存值、有效标签和显式清空值均保留。点击平台状态可管理商品关联。</p>
    <div class="batch-bottom"><div><strong>已选择 {{chosen.length}} 张专辑</strong><small class="muted">Album {{sum(chosen,'album')}} · Track {{sum(chosen,'track')}} 个字段可补全</small></div><button class="btn primary" :disabled="busy||!chosen.some(a=>count(a)>0)" @click="preview()">预览补全</button></div>
  </div>
  <UiDialog :model-value="dialogs" title="补全预览" description="仅使用已有缓存 · 不覆盖已有字段" dialog-class="metadata-fill-dialog" :busy="preparing||running" @update:model-value="v=>{if(!v)closePreview()}">
    <div v-if="preparing||running" class="batch-progress" role="status"><strong>{{running?'正在写入':'正在预览'}} · {{progress.done}} / {{progress.total}}</strong><progress :max="Math.max(1,progress.total)" :value="progress.done"/><small>{{progress.title}}</small></div>
    <template v-else-if="completed"><h2>{{completed.stopped?'已停止':'补全结束'}}</h2><p>已处理 {{completed.albums}} 张专辑，写入 Album {{completed.album}} 项、Track {{completed.track}} 项；失败 {{completed.failed}} 张。</p><p v-if="completed.stopped" class="muted">已经完成的写入保留，未执行的专辑不修改。</p></template>
    <template v-else>
      <div class="batch-scopes"><section v-for="s in scopes" :key="s"><UiCheckbox :model-value="previewFields[s].length>0&&fields[s].length===previewFields[s].length" :indeterminate="fields[s].length>0&&fields[s].length<previewFields[s].length" @update:model-value="v=>toggleScope(s,v)"><strong>{{scopeNames[s]}}</strong></UiCheckbox><div class="batch-fields"><UiCheckbox v-for="k in previewFields[s]" :key="k" :model-value="fields[s].includes(k)" @update:model-value="v=>toggleField(s,k,v)">{{fieldName(s,k)}} <small class="muted">{{fieldCount(s,k)}}</small></UiCheckbox></div></section></div>
      <p class="batch-preview-total"><strong>{{activePlans.length}} 张专辑 · {{totalWrites}} 个字段</strong> <span class="muted">Album {{previewCounts.album}} · Track {{previewCounts.track}}</span></p>
      <details v-for="p in planned" :key="p.albumId" class="batch-detail batch-album-detail" :open="planned.length===1">
        <summary class="batch-album-summary"><span class="batch-summary-title"><strong>{{p.title}}</strong><small class="muted">{{p.artist}}</small></span><small class="batch-summary-count">{{p.visible.length}} 项可写入</small></summary>
        <div v-if="p.visible.length" class="batch-preview-groups">
          <section v-if="p.groups.album.length" class="batch-preview-group">
            <header class="batch-group-head"><strong>Album</strong><small>{{p.groups.album.length}} 项</small></header>
            <div class="batch-group-values"><div v-for="w in p.groups.album" :key="w.field" class="batch-write"><span class="batch-field-label">{{fieldName(w.scope,w.field)}}</span><span class="batch-field-value">{{displayValue(w.value)}}</span><small class="batch-field-source">{{providerNames[w.source]||w.source}}</small></div></div>
          </section>
          <section v-if="p.groups.trackCount" class="batch-preview-group">
            <header class="batch-group-head"><strong>Track</strong><small>{{p.groups.trackCount}} 首 · {{p.groups.writeCount}} 项</small></header>
            <div v-for="d in p.groups.discs" :key="d.disc" class="batch-disc">
              <div class="batch-disc-head"><span>Disc {{d.disc}}</span><small>{{d.tracks.length}} 首 · {{d.count}} 项</small></div>
              <div v-for="t in d.tracks" :key="t.id" class="batch-track-group">
                <div class="batch-track-heading"><span class="batch-track-number">{{t.number||'—'}}</span><strong>{{t.title||'—'}}</strong></div>
                <div class="batch-track-values"><div v-for="w in t.writes" :key="w.field" class="batch-write"><span class="batch-field-label">{{fieldName(w.scope,w.field)}}</span><span class="batch-field-value">{{displayValue(w.value)}}</span><small class="batch-field-source">{{providerNames[w.source]||w.source}}</small></div></div>
              </div>
            </div>
          </section>
        </div><p v-else class="muted">当前范围没有可补全字段。</p>
      </details>
      <details v-if="Object.keys(skipped).length" class="batch-detail"><summary>全部字段未补全原因</summary><p v-for="(n,reason) in skipped" :key="reason" class="muted">{{reason}} · {{n}} 项</p></details>
    </template>
    <div v-if="failures.length" class="batch-errors"><strong>未完成的专辑</strong><p v-for="(f,i) in failures" :key="i" class="error-text">{{f.title}}：{{f.message}}</p></div>
    <template #footer><button v-if="preparing||running" class="btn" :disabled="stop" @click="stop=true">{{stop?'正在停止…':'停止'}}</button><template v-else><button class="btn" @click="closePreview">{{completed?'关闭':'取消'}}</button><button v-if="!completed" class="btn primary" :disabled="!totalWrites" @click="execute">确认写入 {{totalWrites}} 项</button></template></template>
  </UiDialog>
</template>
<style scoped>
:global(.ui-dialog.metadata-fill-dialog){width:min(850px,calc(100vw - 32px));overflow:hidden}:global(.metadata-fill-dialog .ui-dialog-inner){display:flex;flex-direction:column;box-sizing:border-box;max-height:calc(100dvh - 34px)}:global(.metadata-fill-dialog .ui-dialog-head),:global(.metadata-fill-dialog .ui-dialog-footer){flex:none}:global(.metadata-fill-dialog .ui-dialog-content){min-height:0;overflow:auto}

.batch-page{min-width:0;display:flex;flex-direction:column;gap:14px}.batch-intro,.batch-note{font-size:12px;line-height:1.6}.batch-inline{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.batch-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border:1px solid var(--line);border-radius:9px;background:var(--surface)}.batch-stats>div{padding:12px 14px;border-right:1px solid var(--line)}.batch-stats>div:last-child{border:0}.batch-stats small,.batch-stats strong{display:block}.batch-stats small{color:var(--muted);font-size:11px}.batch-stats strong{font-size:25px;font-weight:620;margin-top:5px;font-variant-numeric:tabular-nums}.batch-filters{display:flex;flex-wrap:wrap;align-items:center;gap:8px}.batch-search{flex:1;min-width:180px;position:relative;display:flex;align-items:center}.batch-search .ic{position:absolute;left:10px;width:16px;color:var(--muted);pointer-events:none}.batch-search input{width:100%;padding-left:33px}.batch-filters :deep(.ui-select){flex:1;min-width:115px;max-width:210px}.batch-select{justify-content:flex-start;font-size:12px}.batch-select>.muted{margin-left:auto}.batch-table{overflow-x:auto;max-width:100%;border:1px solid var(--line);border-radius:9px;background:var(--surface)}.batch-table table{width:100%;border-collapse:collapse;min-width:790px;font-size:12px}.batch-table td,.batch-table th{text-align:left;padding:9px 8px;border-bottom:1px solid var(--line);white-space:nowrap}.batch-table th{font-size:11px;color:var(--muted);font-weight:550;background:var(--surface2)}.batch-table tr:last-child td{border-bottom:0}.batch-table tr.selected{background:color-mix(in srgb,var(--accent) 6%,var(--surface))}.batch-table td:first-child,.batch-table th:first-child{padding-left:12px}.batch-album{display:flex;align-items:center;gap:9px;min-width:160px;max-width:290px}.batch-album :deep(.art){width:36px;height:36px;flex:none}.batch-album :deep(.cover-empty svg){width:22px;height:22px}.batch-album>div{min-width:0}.batch-album strong,.batch-album small{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.batch-album small{color:var(--muted);font-size:10px;margin-top:4px}.batch-status{display:inline-flex;align-items:center;gap:5px;border:0;background:transparent;color:var(--muted);padding:5px 0;font-size:11px;cursor:pointer}.batch-status i{width:6px;height:6px;border-radius:50%;background:var(--line2)}.batch-status.cached{color:var(--green)}.batch-status.cached i{background:var(--green)}.batch-status.bound i{background:#b08346}.batch-status:hover{text-decoration:underline}.batch-num{font-variant-numeric:tabular-nums;text-align:right!important}.batch-fillable{color:var(--accent);font-weight:650}.batch-table .batch-inline{flex-wrap:nowrap;gap:2px}.batch-table .batch-empty{text-align:center;padding:28px}.batch-pagination{justify-content:space-between}.batch-bottom{position:sticky;bottom:0;display:flex;justify-content:space-between;align-items:center;gap:10px;padding:12px 14px;border:1px solid var(--line2);border-radius:9px;background:var(--surface);z-index:1}.batch-bottom small{display:block;margin-top:4px;font-size:11px}.batch-scopes{display:grid;grid-template-columns:1fr 1fr;gap:10px}.batch-scopes section{border:1px solid var(--line);padding:12px;border-radius:8px}.batch-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 12px;margin-top:10px}.batch-fields :deep(.ui-checkbox){min-width:0;overflow-wrap:anywhere}.batch-preview-total{margin:14px 0}.batch-detail{border:1px solid var(--line);border-radius:7px;margin:7px 0;padding:9px 10px}.batch-detail summary{cursor:pointer;overflow-wrap:anywhere}.batch-detail p{margin-top:8px;font-size:12px;overflow-wrap:anywhere}.batch-album-detail{padding:0;overflow:hidden}.batch-album-summary{display:flex;gap:10px;align-items:center;padding:13px 14px;list-style:none}.batch-album-summary::-webkit-details-marker{display:none}.batch-album-summary::before{content:'';width:7px;height:7px;border-right:1.5px solid var(--muted);border-bottom:1.5px solid var(--muted);transform:rotate(-45deg);flex:none;margin-right:3px}.batch-album-detail[open]>.batch-album-summary::before{transform:rotate(45deg)}.batch-summary-title{display:grid;gap:3px;flex:1;min-width:0}.batch-summary-title strong{font-size:14px}.batch-summary-title small{font-size:11px}.batch-summary-count{font-size:11px;color:var(--muted);flex:none;font-variant-numeric:tabular-nums}.batch-album-detail[open]>.batch-album-summary{border-bottom:1px solid var(--line)}.batch-preview-groups{display:grid;gap:14px;padding:12px}.batch-preview-group{min-width:0;border:1px solid var(--line);border-radius:8px;overflow:hidden}.batch-group-head{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:9px 12px;background:var(--surface2);border-bottom:1px solid var(--line);font-size:12px}.batch-group-head small,.batch-disc-head small{font-size:11px;color:var(--muted);font-variant-numeric:tabular-nums}.batch-group-values{padding:3px 12px}.batch-disc-head{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px 12px;color:var(--muted);font-size:11px;border-bottom:1px solid var(--line)}.batch-disc+.batch-disc{border-top:1px solid var(--line2)}.batch-track-group{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2.4fr);gap:12px;padding:10px 12px;align-items:start}.batch-track-group+.batch-track-group{border-top:1px solid var(--line)}.batch-track-heading{display:flex;gap:7px;align-items:baseline;min-width:0;font-size:12px;line-height:1.5}.batch-track-heading strong{font-weight:550;overflow-wrap:anywhere;min-width:0}.batch-track-number{color:var(--muted);font-variant-numeric:tabular-nums;min-width:20px;flex:none}.batch-track-values{display:grid;gap:2px;min-width:0}.batch-write{display:grid;grid-template-columns:minmax(70px,.9fr) minmax(0,2.2fr) minmax(58px,.7fr);align-items:baseline;gap:8px;font-size:12px;padding:4px 0;overflow-wrap:anywhere;line-height:1.5}.batch-group-values .batch-write+.batch-write{border-top:1px solid var(--line)}.batch-field-label,.batch-field-source{color:var(--muted)}.batch-field-value{white-space:pre-wrap;min-width:0}.batch-field-source{font-size:10px;text-align:right}.batch-album-detail>p{padding:0 14px 12px}.batch-progress{display:grid;gap:8px}.batch-progress progress{width:100%;accent-color:var(--accent)}.batch-errors{margin-top:12px;display:grid;gap:6px}.batch-errors p{overflow-wrap:anywhere}.batch-page button:disabled{cursor:default;opacity:.55}@media(max-width:640px){.batch-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.batch-stats>div:nth-child(2){border-right:0}.batch-stats>div:nth-child(-n+2){border-bottom:1px solid var(--line)}.batch-filters :deep(.ui-select){max-width:none}.batch-select>.muted{margin-left:0}.batch-track-group{grid-template-columns:1fr;gap:5px;padding:9px 10px}.batch-track-values{padding-left:27px}.batch-write{grid-template-columns:minmax(64px,.85fr) minmax(0,1.6fr) minmax(46px,.6fr);gap:6px}.batch-preview-groups{padding:8px;gap:10px}.batch-album-summary{padding:11px 10px}.batch-summary-count{max-width:70px;text-align:right}.batch-group-values{padding:3px 10px}.batch-bottom{position:static}.batch-scopes{grid-template-columns:1fr;gap:6px}.batch-scopes section{padding:8px}.batch-fields{font-size:12px}}
</style>

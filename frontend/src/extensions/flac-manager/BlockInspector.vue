<script setup>
import {ref,computed} from 'vue'
import {Plus,Trash2,ArrowUp,ArrowDown,GripVertical} from 'lucide-vue-next'
import TagEditor from './TagEditor.vue'
import ArtworkEditor from './ArtworkEditor.vue'
import UiDialog from '../../components/ui/UiDialog.vue'
import {humanSize,exactSize} from './format.js'
const props=defineProps({snapshot:Object,drafts:Array,split:Boolean,separate:Boolean});const emit=defineEmits(['changed'])
const names={0:'STREAMINFO',1:'PADDING',2:'APPLICATION',3:'SEEKTABLE',4:'VORBIS COMMENT',5:'CUESHEET',6:'PICTURE'}
const detailPane=ref(null);const active=ref('b0'),insertOpen=ref(false),insertType=ref('6'),error=ref(''),dropTarget=ref(null);let seq=0,drag=null
const layout=computed(()=>props.drafts[0]?.layout||[])
const compatible=computed(()=>props.drafts.every(d=>JSON.stringify(d.original.blocks.map(b=>b.code))===JSON.stringify(props.snapshot.blocks.map(b=>b.code))&&JSON.stringify(d.layout.map(b=>[b.id,b.code]))===JSON.stringify(layout.value.map(b=>[b.id,b.code]))))
const block=computed(()=>layout.value.find(b=>b.id===active.value));const original=computed(()=>block.value?.index!=null?props.snapshot.blocks[block.value.index]:null)
const tagsBlock=computed(()=>layout.value.find(b=>b.code===4));const vendors=computed(()=>[...new Set(props.drafts.map(d=>d.vendor))]);const currentPosition=computed(()=>layout.value.findIndex(b=>b.id===active.value))
const choices=computed(()=>[{label:'06 · PICTURE',value:'6'},{label:'01 · PADDING',value:'1'},...(!tagsBlock.value?[{label:'04 · VORBIS COMMENT',value:'4'}]:[])])
const padValues=computed(()=>block.value?.code===1?[...new Set(props.drafts.map(d=>{const b=d.layout.find(x=>x.id===block.value.id);return b?.length??d.original.blocks[b?.index]?.length??8192}))]:[])
const fieldLabels={audio_md5:'Audio MD5',bits_per_sample:'Bits Per Sample',channels:'Channels',max_blocksize:'Maximum Block Size',min_blocksize:'Minimum Block Size',max_framesize:'Maximum Frame Size',min_framesize:'Minimum Frame Size',sample_rate:'Sample Rate (Hz)',total_samples:'Total Samples'}
function fieldLabel(key){return fieldLabels[key]||key.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase())}
function changed(){emit('changed')}
function select(id){active.value=id;error.value='';if(props.split&&detailPane.value)detailPane.value.scrollTop=0}
function sizeBytes(b){return b.code===1&&b.length!==undefined?b.length:b.index===null?null:props.snapshot.blocks[b.index].length}
function size(b){const n=sizeBytes(b);return n===null?'New':humanSize(n)}
function modified(b){return b.index===null||b.picture||b.length!==undefined||b.code===4&&props.drafts.some(d=>d.vendor!==d.original.vendor||JSON.stringify(d.tags)!==JSON.stringify(d.original.tags))}
function insert(){if(!compatible.value)return;const code=Number(insertType.value);if(code===4&&tagsBlock.value)return;const id='new'+(++seq);for(const d of props.drafts){const pos=d.layout.findIndex(b=>b.code===1);const b={id,index:null,code};if(code===1)b.length=8192;if(code===4){d.tags=[];d.vendor=''}d.layout.splice(code===1||pos<0?d.layout.length:pos,0,b)}insertOpen.value=false;select(id);changed()}
function remove(){if(!compatible.value||!block.value||block.value.code===0)return;const id=block.value.id;const pos=currentPosition.value;for(const d of props.drafts)d.layout=d.layout.filter(b=>b.id!==id);select(layout.value[Math.min(pos,layout.value.length-1)].id);changed()}
function reorder(id,boundary){if(!compatible.value)return;const i=layout.value.findIndex(b=>b.id===id);if(i<=0)return;const to=Math.max(1,boundary-(i<boundary?1:0));if(i===to)return;for(const d of props.drafts)d.layout.splice(to,0,d.layout.splice(i,1)[0]);changed()}
function shift(dir){const i=currentPosition.value;if(i<=0||i+dir<1||i+dir>=layout.value.length)return;reorder(active.value,dir>0?i+2:i-1)}
function over(i,event){if(!drag)return;const r=event.currentTarget.getBoundingClientRect();dropTarget.value={i,after:event.clientY>=r.top+r.height/2};if(event.dataTransfer)event.dataTransfer.dropEffect='move'}
function drop(i,event){if(!drag)return;over(i,event);reorder(drag,i+(dropTarget.value?.after?1:0));drag=null;dropTarget.value=null}
function vendor(value){for(const d of props.drafts)d.vendor=value;changed()}
function padding(value){const n=Number(value);if(value.trim()===''||!Number.isInteger(n)||n<0||n>16777215){error.value='请输入 0–16777215 的整数';return}error.value='';for(const d of props.drafts){const b=d.layout.find(x=>x.id===active.value);const orig=d.original.blocks[b.index]?.length;if(b.index!==null&&n===orig)delete b.length;else b.length=n}changed()}
</script>
<template>
<div class="fm-block-workspace">
  <Teleport to="#fm-block-target" :disabled="!separate">
  <div class="fm-block-top">
    <div class="fm-toolbar fm-block-toolbar"><div class="fm-block-heading"><strong>Blocks</strong><span class="muted small">{{layout.length}} blocks</span></div><div class="fm-toolbar fm-header-actions"><button class="btn fm-small" title="Insert Block" aria-label="Insert Block" :disabled="!compatible" @click="insertType='6';insertOpen=true"><Plus class="ic"/><span class="fm-action-label">Insert Block</span></button><button class="btn fm-small" title="删除选中 Block" aria-label="删除选中 Block" :disabled="!compatible||!block||block.code===0" @click="remove"><Trash2 class="ic"/><span class="fm-action-label">删除</span></button><button class="btn fm-small" aria-label="上移 Block" title="上移 Block" :disabled="!compatible||currentPosition<=1" @click="shift(-1)"><ArrowUp class="ic"/></button><button class="btn fm-small" aria-label="下移 Block" title="下移 Block" :disabled="!compatible||currentPosition<1||currentPosition===layout.length-1" @click="shift(1)"><ArrowDown class="ic"/></button></div></div>
    <div v-if="!compatible" class="notice small">所选文件的 Block 结构不同，当前查看首个文件。请选择结构一致的文件进行批量编辑。</div>
    <div class="fm-blocks fm-block-list" role="listbox" aria-label="Metadata Blocks">
      <div v-for="(b,i) in layout" :key="b.id" class="fm-block-row" :class="{'drop-before':dropTarget?.i===i&&!dropTarget.after,'drop-after':dropTarget?.i===i&&dropTarget.after}" @dragover.prevent="over(i,$event)" @drop.prevent="drop(i,$event)" @dragleave="!$event.currentTarget.contains($event.relatedTarget)&&(dropTarget=null)">
        <span class="fm-block-grip" :draggable="compatible&&b.code!==0" :title="b.code===0?'STREAMINFO 固定在首位':'拖拽移动 Block'" @dragstart="drag=b.id;$event.dataTransfer.effectAllowed='move';$event.dataTransfer.setData('text/plain',b.id)" @dragend="drag=null;dropTarget=null"><GripVertical class="ic"/></span>
        <button class="fm-block" role="option" :aria-selected="active===b.id" :class="{selected:active===b.id}" :title="b.index!==null?`#${i+1} · 原始 offset ${snapshot.blocks[b.index].offset}`:`#${i+1} · New`" @click="select(b.id)"><span class="fm-code">{{String(b.code).padStart(2,'0')}}</span><span><strong>{{names[b.code]||'UNKNOWN'}}</strong><small>#{{i+1}}<template v-if="b.index!==null"> · 原始 offset {{snapshot.blocks[b.index].offset}}</template></small></span><span class="fm-block-size" :title="exactSize(sizeBytes(b))">{{size(b)}}<span v-if="modified(b)" class="fm-draft-mark">Draft</span><span v-if="i===layout.length-1" class="muted small">LAST</span></span></button>
      </div>
    </div>
  </div>
  </Teleport>
  <header v-if="block" class="fm-detail-heading fm-merged-heading"><div class="fm-heading-text"><h2>{{names[block.code]||'UNKNOWN'}}</h2><span class="muted small fm-filename" :title="snapshot.rel">{{snapshot.rel.split('/').at(-1)}}<template v-if="drafts.length>1"> · First of {{drafts.length}} files</template></span></div><span class="muted small fm-block-location">Block #{{currentPosition+1}} · Code {{block.code}}<template v-if="original"> · 原始 <span :title="exactSize(original.length)">{{humanSize(original.length)}}</span> · Offset {{original.offset}}</template></span></header>
  <div ref="detailPane" class="fm-block-detail">
    <!-- Keep the tag editor mounted across block navigation, so undo history is retained. -->
    <div v-if="tagsBlock" v-show="block?.code===4" :key="tagsBlock.id" class="fm-tab">
      <div class="fm-form"><label>Vendor String<input class="field" :disabled="!compatible" :value="vendors.length===1?vendors[0]:''" :placeholder="vendors.length>1?'≪Multivalued≫':''" @input="vendor($event.target.value)"></label></div>
      <div :inert="!compatible"><TagEditor :drafts="drafts" @changed="changed"/></div>
    </div>
    <ArtworkEditor v-if="block?.code===6" :key="block.id" :block="block" :snapshot="snapshot" :drafts="drafts" :editable="compatible" @changed="changed"/>
    <div v-if="block?.code===1" class="fm-tab fm-form"><label>Padding Length (bytes)<input class="field" type="number" min="0" max="16777215" step="1" :disabled="!compatible" :value="padValues.length===1?padValues[0]:''" :placeholder="padValues.length>1?'≪Multivalued≫':''" @change="padding($event.target.value)"></label><p class="muted small">Mutagen 保存时将 Padding 合并为末尾单块；全部删除后为 0 bytes。预览会展示最终布局。</p></div>
    <div v-if="block?.code===3&&original" class="fm-tab fm-detail">
      <dl class="kv">
        <div><dt>Seekpoints</dt><dd>{{original.detail.seekpoints}}</dd></div>
        <div v-if="original.detail.trailing_bytes"><dt>Trailing Bytes</dt><dd :title="exactSize(original.detail.trailing_bytes)">{{humanSize(original.detail.trailing_bytes)}}</dd></div>
      </dl>
      <p class="muted small">不提供 Seekpoint 详细预览。</p>
    </div>
    <div v-if="block&&![1,3,4,6].includes(block.code)&&original" class="fm-tab fm-detail"><dl class="kv" :class="{'fm-stream-grid':block.code===0}"><div v-for="(value,key) in original.detail" v-show="key!=='duration'" :key="key" :class="{'fm-wide-value':key==='audio_md5'}"><dt>{{fieldLabel(key)}}</dt><dd><pre v-if="typeof value==='object'">{{JSON.stringify(value,null,2)}}</pre><template v-else-if="['min_framesize','max_framesize','trailing_bytes'].includes(key)"><span :title="exactSize(value)">{{humanSize(value)}}</span></template><template v-else>{{value}}</template></dd></div></dl></div>
      <div v-if="original" class="fm-block-hash"><span class="muted small">Original Payload SHA-256</span><span class="fm-hash" :title="original.sha256">{{original.sha256}}</span></div>
    <p v-if="error" class="error-text">{{error}}</p>
  </div>
  <UiDialog v-model="insertOpen" title="Insert Metadata Block"><div class="fm-form"><div class="fm-insert-choices" role="group" aria-label="Block Type"><button v-for="choice in choices" :key="choice.value" type="button" class="btn" :class="{primary:insertType===choice.value}" :aria-pressed="insertType===choice.value" @click="insertType=choice.value">{{choice.label}}</button></div><p class="muted small">{{insertType==='6'?'插入 Picture 草稿后选择 JPEG / PNG。':insertType==='1'?'插入 8.19 KB Padding 草稿。':'插入空 Vorbis Comment 草稿。'}}</p></div><template #footer><button class="btn" @click="insertOpen=false">取消</button><button class="btn primary" @click="insert">插入</button></template></UiDialog>
</div>
</template>

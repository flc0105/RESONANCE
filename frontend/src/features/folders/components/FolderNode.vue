<script setup>
import {ref,watch,computed,inject,onBeforeUnmount} from 'vue'
import {ChevronRight,ChevronDown,Folder,FolderOpen,RefreshCw,HardDrive} from 'lucide-vue-next'
import {createFolderLoader} from '../folder-data.js'
import {useLibrary} from '../../library/library'
const props=defineProps({library:Object,name:String,path:{type:String,default:''},selectedLibrary:String,selectedPath:String,hideSelection:Boolean,level:{type:Number,default:0}})
const emit=defineEmits(['navigate','folder-menu'])
const l=useLibrary(), loader=inject('folderLoader',null)||createFolderLoader()
const retrySignal=inject('folderRetry',null)
const contextMenu=inject('folderContext',null)
const contextTarget=computed(()=>contextMenu?.value?.origin==='tree'&&contextMenu.value.library_id===props.library.id&&contextMenu.value.path===props.path)
const open=ref(false),loaded=ref(false),busy=ref(false),children=ref([]),error=ref('')
let requested=-1,serial=0
const selected=computed(()=>!props.hideSelection&&props.library.id===props.selectedLibrary&&props.path===props.selectedPath)
const leaf=computed(()=>loaded.value&&!children.value.length&&!error.value)
const expanded=computed(()=>open.value&&children.value.length>0)
async function load(){
  const revision=l.revision
  if(requested===revision&&(loaded.value||busy.value))return
  requested=revision;const n=++serial;error.value=''
  const cached=loader.peek(props.library.id,props.path,revision)
  if(cached!==null){children.value=cached.filter(x=>x.directory);loaded.value=true;busy.value=false;return}
  busy.value=true
  try{const rows=await loader.load(props.library.id,props.path,revision);if(n===serial){children.value=rows.filter(x=>x.directory);loaded.value=true}}
  catch(e){if(n===serial){error.value=e.message;requested=-1}}
  finally{if(n===serial)busy.value=false}
}
function retry(){if(retrySignal)retrySignal.value={library_id:props.library.id,path:props.path};else load()}
if(retrySignal)watch(retrySignal,target=>{if(target.library_id===props.library.id&&target.path===props.path)load()})
function toggle(){if(leaf.value)return;open.value=!open.value;if(open.value)load()}
// Watch each primitive separately. Library refresh and query object replacement
// must not reopen an intentionally collapsed node.
watch([()=>props.selectedLibrary,()=>props.selectedPath],()=>{
  if(props.library.id===props.selectedLibrary&&(props.path===''||props.selectedPath===props.path||props.selectedPath?.startsWith(props.path+'/'))){open.value=true;load()}
},{immediate:true})
watch(()=>l.revision,()=>{if(open.value)load();else {requested=-1;loaded.value=false}})
onBeforeUnmount(()=>serial++)
</script>
<template>
  <div class="folder-node">
    <div data-context-hold @contextmenu.prevent.stop="emit('folder-menu',$event,library.id,path,name)" class="node-line" :class="{chosen:selected,'context-target':contextTarget}" :style="{'--level':level}">
      <button class="icon-btn node-expand" :class="{'node-leaf':leaf}" :disabled="leaf" :aria-label="open?'收起':'展开'" :aria-expanded="expanded" :aria-busy="busy" @click.stop="toggle"><component :is="expanded?ChevronDown:ChevronRight" class="ic"/></button>
      <button class="plain-button node-name" :title="name" @click="emit('navigate',library.id,path)"><component :is="!path?HardDrive:expanded?FolderOpen:Folder" class="ic"/><span>{{name}}</span></button>
      <button v-if="error&&open" type="button" class="icon-btn node-retry" @click.stop="retry" aria-label="加载失败 · 重试" :title="'加载失败 · 重试：'+error"><RefreshCw class="ic"/></button>
    </div>
    <div v-show="open&&!leaf" class="node-children">
      <FolderNode v-for="f in children" :key="f.rel" :library="library" :name="f.name" :path="f.rel" :selected-library="selectedLibrary" :selected-path="selectedPath" :hide-selection="hideSelection" :level="level+1" @navigate="(id,path)=>emit('navigate',id,path)" @folder-menu="(...args)=>emit('folder-menu',...args)"/>
    </div>
  </div>
</template>

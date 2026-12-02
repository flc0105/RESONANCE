<script setup>
import {computed,ref} from 'vue'
import {Upload,Download,Trash2,Star,StarOff,Puzzle} from 'lucide-vue-next'
import Cover from './Cover.vue'
import UiActionMenu from './ui/UiActionMenu.vue'
import UiDialog from './ui/UiDialog.vue'
import {api} from '../api'
import {useLibrary} from '../stores/library'
import {useExtensions} from '../extensions/host.js'
const props=defineProps({artist:{type:Object,required:true}})
const emit=defineEmits(['changed'])
const library=useLibrary(),picker=ref(null),busy=ref(false),deleting=ref(false)
const extensions=useExtensions()
const extensionActions=computed(()=>extensions?.actions('artist.actions')||[])
const path=computed(()=>'/artists/'+props.artist.id+'/avatar')
const actions=computed(()=>[
  {key:'pin',label:props.artist.pinned?'取消置顶':'置顶',icon:props.artist.pinned?StarOff:Star},
  {key:'upload',label:'修改头像',icon:Upload},
  ...extensionActions.value.map(action=>({key:action.key,label:action.label,icon:Puzzle})),
  ...(props.artist.custom_avatar?[{key:'original',label:'下载原图',icon:Download},{key:'delete',label:'删除头像',icon:Trash2,danger:true}]:[])
])
function select(key){
  const action=extensionActions.value.find(item=>item.key===key)
  if(action)return extensions.open(action,{artistId:props.artist.id,name:props.artist.name})
  if(key==='pin')return togglePin()
  if(key==='upload')picker.value?.click()
  else if(key==='original'){
    const a=document.createElement('a');a.href='/api'+path.value;a.download='';a.click()
  }else if(key==='delete')deleting.value=true
}
async function togglePin(){
  if(busy.value)return
  const pinned=!props.artist.pinned;busy.value=true
  try{await api('/artists/'+props.artist.id+'/pin','PUT',{pinned});library.notify(pinned?'已置顶':'已取消置顶');emit('changed')}
  catch(e){library.fail(e);emit('changed')}finally{busy.value=false}
}
async function change(event){
  const file=event.target.files?.[0];event.target.value='';if(!file||busy.value)return
  if(file.size>150*1024**2){library.fail(new Error('图片不能超过 150 MiB'));return}
  const form=new FormData();form.append('image',file);busy.value=true
  try{await api(path.value,'POST',form);library.notify('头像已更新');emit('changed')}
  catch(e){library.fail(e);emit('changed')}finally{busy.value=false}
}
async function remove(){
  if(busy.value)return;busy.value=true
  try{await api(path.value,'DELETE');deleting.value=false;library.notify('已恢复默认头像');emit('changed')}
  catch(e){library.fail(e);emit('changed')}finally{busy.value=false}
}
</script>
<template>
  <RouterLink class="artist-card" :to="{path:'/tracks',query:{artist_id:artist.id}}">
    <UiActionMenu :items="actions" :disabled="busy" label="头像操作" @select="select">
      <template #context><span class="artist-avatar"><Cover :cover="artist.cover" :alt="artist.name"/><span v-if="artist.pinned" class="artist-pin" title="已置顶" role="img" aria-label="已置顶"><Star :size="13" :stroke-width="1.6" fill="currentColor" aria-hidden="true"/></span></span></template>
    </UiActionMenu>
    <h2>{{artist.name}}</h2><p>{{artist.count}} 首曲目</p>
  </RouterLink>
  <input ref="picker" type="file" accept="image/jpeg,image/png,image/webp" hidden @change="change">
  <UiDialog v-model="deleting" title="删除头像" description="恢复默认头像，并删除不再使用的原图和缩略图。" :busy="busy">
    <template #footer><button type="button" class="btn" :disabled="busy" @click="deleting=false">取消</button><button type="button" class="btn primary" :disabled="busy" @click="remove">删除头像</button></template>
  </UiDialog>
</template>
<style scoped>
.artist-avatar{position:relative;display:block;max-width:145px;margin:auto}
.artist-pin{position:absolute;right:3%;bottom:3%;display:grid;place-items:center;width:25px;height:25px;border:2px solid var(--surface);border-radius:50%;background:var(--accent);color:var(--surface);box-shadow:0 2px 6px #0003;pointer-events:none}
@media(max-width:740px){.artist-avatar{max-width:110px}.artist-pin{width:23px;height:23px}}
</style>

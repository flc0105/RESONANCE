<script setup>
import {Mount} from '../../../extensions/extension-contracts.js'
import {computed,ref} from 'vue'
import {Upload,Download,Trash2,Star,StarOff,Puzzle} from 'lucide-vue-next'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import {api} from '../../../core/http/api'
import {useLibrary} from '../library'
import {useExtensions} from '../../../extensions/host.js'
const props=defineProps({artist:{type:Object,required:true},role:String})
const emit=defineEmits(['changed'])
const library=useLibrary(),picker=ref(null),busy=ref(false),deleting=ref(false)
const extensions=useExtensions()
const extensionActions=computed(()=>extensions?.actions(Mount.ARTIST_ACTIONS)||[])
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
  try{await api((props.role==='composer'?'/composers/':'/artists/')+props.artist.id+'/pin','PUT',{pinned});library.notify(pinned?'已置顶':'已取消置顶');emit('changed')}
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
  <slot :actions="actions" :select="select" :busy="busy"/>
  <input ref="picker" type="file" accept="image/jpeg,image/png,image/webp" hidden @change="change">
  <UiDialog v-model="deleting" title="删除头像" description="恢复默认头像，并删除不再使用的原图和缩略图。" :busy="busy">
    <template #footer><button type="button" class="btn" :disabled="busy" @click="deleting=false">取消</button><button type="button" class="btn primary" :disabled="busy" @click="remove">删除头像</button></template>
  </UiDialog>
</template>

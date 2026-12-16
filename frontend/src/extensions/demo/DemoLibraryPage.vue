<script setup>
import {ID} from './index.js'
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {Folder,FolderTree} from 'lucide-vue-next'
import {dispatch} from '../dispatch.js'
const libraries=ref([]),loading=ref(true),error=ref('')
let controller
async function load(){
  controller?.abort()
  const request=controller=new AbortController()
  loading.value=true;error.value='';libraries.value=[]
  try{
    const data=await dispatch(ID,'library.list',{},request.signal)
    if(request.signal.aborted)return
    const rows=[]
    // Only ask for immediate children of each configured online library.
    for(const library of data){
      if(request.signal.aborted)return
      const row={...library,children:[],error:''}
      if(library.online){
        try{
          const entries=await dispatch(ID,'library.folders',{library_id:library.id},request.signal)
          row.children=entries
        }catch(e){if(request.signal.aborted)return;row.error=e.message}
      }
      if(request.signal.aborted)return
      rows.push(row)
    }
    libraries.value=rows
  }catch(e){if(!request.signal.aborted)error.value=e.message}
  finally{if(!request.signal.aborted)loading.value=false}
}
onMounted(load)
onBeforeUnmount(()=>controller?.abort())
</script>
<template>
  <div class="demo-library">
    <div class="demo-toolbar"><p class="muted">已配置的音乐库及一级子目录</p><button class="btn" type="button" :disabled="loading" @click="load">刷新</button></div>
    <p v-if="loading" class="muted" role="status">正在读取目录库…</p>
    <p v-else-if="error" class="error-text" role="alert">{{error}}</p>
    <p v-else-if="!libraries.length" class="empty-state">尚未配置音乐库目录</p>
    <section v-for="library in libraries" :key="library.id" class="panel demo-library-entry">
      <div class="demo-library-entry-title"><FolderTree class="ic"/><div><strong>{{library.name}}</strong><small class="muted">{{library.path}}</small></div><span class="muted small">{{library.online?'在线':'离线'}}</span></div>
      <p v-if="library.error" class="error-text" role="alert">{{library.error}}</p>
      <p v-else-if="!library.online" class="muted small">目录当前不可用</p>
      <p v-else-if="!library.children.length" class="muted small">没有一级子目录</p>
      <ul v-else class="demo-children"><li v-for="child in library.children" :key="child.rel"><Folder class="ic"/><span>{{child.name}}</span></li></ul>
    </section>
  </div>
</template>
<style scoped>
.demo-library{display:grid;gap:14px;min-width:0}.demo-toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.demo-toolbar p{margin:0}.demo-library-entry{padding:16px;min-width:0}.demo-library-entry-title{display:flex;align-items:center;gap:10px}.demo-library-entry-title>div{flex:1;min-width:0;overflow-wrap:anywhere}.demo-library-entry-title small{display:block;margin-top:4px}.demo-library-entry-title>.ic,.demo-children .ic{flex-shrink:0;color:var(--muted);width:18px;height:18px}.demo-library-entry-title>span{flex-shrink:0}.demo-children{list-style:none;padding:0 0 0 18px;margin:14px 0 0;border-left:1px solid var(--line2)}.demo-children li{display:flex;align-items:center;gap:8px;padding:7px 0;overflow-wrap:anywhere;min-width:0}.demo-children span{min-width:0}
</style>

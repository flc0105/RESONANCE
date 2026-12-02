<script setup>
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {Folder,FolderTree} from 'lucide-vue-next'
import {api,query} from '../../api.js'
const roots=ref([]),loading=ref(true),error=ref('')
let controller
async function load(){
  controller?.abort()
  const request=controller=new AbortController()
  loading.value=true;error.value='';roots.value=[]
  try{
    const data=await api('/stats','GET',undefined,request.signal)
    if(request.signal.aborted)return
    const rows=[]
    // Only ask for immediate children of each configured online root.
    for(const root of data.roots){
      if(request.signal.aborted)return
      const row={...root,children:[],error:''}
      if(root.online){
        try{
          const entries=await api('/folders/'+encodeURIComponent(root.id)+'?'+query({path:''}),'GET',undefined,request.signal)
          row.children=entries.filter(entry=>entry.directory)
        }catch(e){if(request.signal.aborted)return;row.error=e.message}
      }
      if(request.signal.aborted)return
      rows.push(row)
    }
    roots.value=rows
  }catch(e){if(!request.signal.aborted)error.value=e.message}
  finally{if(!request.signal.aborted)loading.value=false}
}
onMounted(load)
onBeforeUnmount(()=>controller?.abort())
</script>
<template>
  <div class="demo-library">
    <div class="demo-toolbar"><p class="muted">已配置的音乐库及一级子目录 · 只读</p><button class="btn" type="button" :disabled="loading" @click="load">刷新</button></div>
    <p v-if="loading" class="muted" role="status">正在读取目录库…</p>
    <p v-else-if="error" class="error-text" role="alert">{{error}}</p>
    <p v-else-if="!roots.length" class="empty-state">尚未配置音乐库目录</p>
    <section v-for="root in roots" :key="root.id" class="panel demo-root">
      <div class="demo-root-title"><FolderTree class="ic"/><div><strong>{{root.name}}</strong><small class="muted">{{root.path}}</small></div><span class="muted small">{{root.online?'在线':'离线'}}</span></div>
      <p v-if="root.error" class="error-text" role="alert">{{root.error}}</p>
      <p v-else-if="!root.online" class="muted small">目录当前不可用</p>
      <p v-else-if="!root.children.length" class="muted small">没有一级子目录</p>
      <ul v-else class="demo-children"><li v-for="child in root.children" :key="child.rel"><Folder class="ic"/><span>{{child.name}}</span></li></ul>
    </section>
  </div>
</template>
<style scoped>
.demo-library{display:grid;gap:14px;min-width:0}.demo-toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.demo-toolbar p{margin:0}.demo-root{padding:16px;min-width:0}.demo-root-title{display:flex;align-items:center;gap:10px}.demo-root-title>div{flex:1;min-width:0;overflow-wrap:anywhere}.demo-root-title small{display:block;margin-top:4px}.demo-root-title>.ic,.demo-children .ic{flex-shrink:0;color:var(--muted);width:18px;height:18px}.demo-root-title>span{flex-shrink:0}.demo-children{list-style:none;padding:0 0 0 18px;margin:14px 0 0;border-left:1px solid var(--line2)}.demo-children li{display:flex;align-items:center;gap:8px;padding:7px 0;overflow-wrap:anywhere;min-width:0}.demo-children span{min-width:0}
</style>

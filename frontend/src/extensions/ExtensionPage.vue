<script setup>
import {computed,shallowRef,ref,watch,provide} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {useExtensions} from './host.js'
import {pageContext} from './registry.js'
import {getWorkspace} from '../app/workspace.js'
const route=useRoute(),router=useRouter(),host=useExtensions()
const page=computed(()=>host.pages().find(p=>p.path===route.path))
const context=computed(()=>page.value?pageContext(page.value,route.query):null)
const component=shallowRef(null),error=ref(''),retry=ref(0)
// Pages can mount their own actions into the existing title row.
const headerActions=ref(null)
provide('extensionPageActions',headerActions)
// Unmount on page/context changes and ignore an import completed after navigation.
watch([()=>host.status.value,()=>route.fullPath,()=>!!page.value,retry],async ([status],_,onCleanup)=>{
  let current=true;onCleanup(()=>{current=false})
  component.value=null;error.value=''
  if(route.name!=='extension-page'&&!route.meta?.extensionPage)return
  if(!getWorkspace().online){router.replace(getWorkspace().homePath());return}
  if(status!=='ready')return
  const selected=page.value
  if(!selected){router.replace(getWorkspace().homePath());return}
  if(!context.value){error.value='缺少页面所需的上下文，请从对应菜单打开。';return}
  try{
    const module=await selected.component()
    if(current)component.value=module.default
  }catch(e){if(current)error.value=e.message||'无法打开扩展页面'}
},{immediate:true,flush:'sync'})
</script>
<template>
  <component v-if="page?.layout==='full'&&component&&context" :is="component" :key="route.fullPath"/>
  <section v-else class="view runtime-view extension-page">
    <div class="section-head"><div class="extension-page-title"><div class="eyebrow">EXTENSIONS</div><h1>{{page?.label||'扩展页面'}}</h1></div><div ref="headerActions" class="extension-page-actions"/></div>
    <p v-if="host.status.value==='error'" class="error-text" role="alert">无法读取扩展列表，请刷新页面后重试。</p>
    <div v-else-if="error"><p class="error-text" role="alert">{{error}}</p><button v-if="context" class="btn" type="button" @click="retry++">重试</button></div>
    <component v-else-if="component&&context" :is="component" :key="route.fullPath" v-bind="page.contextKeys?.length?{context}:{}"/>
    <p v-else class="muted" role="status">正在加载…</p>
  </section>
</template>
<style scoped>.extension-page{min-width:0}.extension-page h1{overflow-wrap:anywhere}.extension-page-title{min-width:0}.extension-page-actions{flex:none;align-self:flex-end}.extension-page-actions:empty{display:none}</style>

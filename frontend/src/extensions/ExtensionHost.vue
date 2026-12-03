<script setup>
import UiDialog from '../components/ui/UiDialog.vue'
import {useExtensions} from './host.js'
const {active,open,close}=useExtensions()
</script>
<template>
  <UiDialog :model-value="!!active" :title="active?.action.label||''" :description="active?.action.descriptionKey?active.context?.[active.action.descriptionKey]:undefined" :dialog-class="active?.action.dialogClass" @update:model-value="value=>{if(!value)close()}">
    <template v-if="active">
      <div v-if="active.error">
        <p class="error-text" role="alert">{{active.error}}</p>
        <button class="btn" type="button" @click="open(active.action,active.context)">重试</button>
      </div>
      <component v-else-if="active.component" :is="active.component" :context="active.context" @close="close"/>
      <p v-else class="muted" role="status">正在加载…</p>
    </template>
    <template v-if="!active?.component||!active.action.customFooter" #footer><button class="btn" type="button" @click="close">关闭</button></template>
  </UiDialog>
</template>

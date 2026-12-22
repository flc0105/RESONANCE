<script setup>
import {ref} from 'vue'
import UiDialog from '../shared/ui/UiDialog.vue'
import {useExtensions} from './host.js'
const {active,retry,close}=useExtensions()
const footerActions=ref(null)
</script>
<template>
  <component v-if="active?.action.ownsDialog&&active.component" :is="active.component" :key="active.token" :context="active.context" v-on="{close:active.dismiss,result:active.acceptResult}"/>
  <UiDialog v-else :model-value="!!active" :title="active?.action.label||''" :description="active?.action.descriptionKey?active.context?.[active.action.descriptionKey]:undefined" :dialog-class="active?.action.dialogClass" @update:model-value="value=>{if(!value)close()}">
    <template v-if="active">
      <div v-if="active.error">
        <p class="error-text" role="alert">{{active.error}}</p>
        <button class="btn" type="button" @click="retry">重试</button>
      </div>
      <component v-else-if="active.component" :is="active.component" v-bind="active.action.customFooter?{footerActions}:{}" :key="active.token" :context="active.context" v-on="{close:active.dismiss,result:active.acceptResult}"/>
      <p v-else class="muted" role="status">正在加载…</p>
    </template>
    <template #footer>
      <div v-if="active?.component&&active.action.customFooter" ref="footerActions" style="display:contents"/>
      <button v-else class="btn" type="button" @click="close">关闭</button>
    </template>
  </UiDialog>
</template>

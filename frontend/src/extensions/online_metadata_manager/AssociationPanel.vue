<script setup>
import {ID} from './index.js'
import {ref} from 'vue'
import UiDialog from '../../shared/ui/UiDialog.vue'
import MetadataPanel from '../shared/catalog/MetadataPanel.vue'
import {dispatch} from '../dispatch.js'
const request=dispatch.bind(null,ID)
const props=defineProps({context:{type:Object,required:true}})
const emit=defineEmits(['result','close'])
const headerActions=ref(null),footerActions=ref(null),busy=ref(false)
</script>
<template>
  <UiDialog :model-value="true" :busy="busy" title="平台商品关联" dialog-class="organizer-dialog association-dialog" @update:model-value="value=>{if(!value)emit('close')}">
    <template #header-actions><span ref="headerActions" class="association-header-actions"/></template>
    <MetadataPanel :request="request" :context="{...props.context,field:'identifiers'}" :header-actions="headerActions" :footer-actions="footerActions" @busy="busy=$event" @result="emit('result',$event)" @close="emit('close')"/>
    <template #footer><div ref="footerActions" class="association-footer-actions"/></template>
  </UiDialog>
</template>
<style scoped>
.association-header-actions{display:flex;align-items:center;flex:none}
.association-footer-actions{display:contents}
</style>

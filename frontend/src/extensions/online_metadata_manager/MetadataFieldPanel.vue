<script setup>
import {ref} from 'vue'
import UiDialog from '../../shared/ui/UiDialog.vue'
import {ID} from './index.js'
import MetadataPanel from '../shared/catalog/MetadataPanel.vue'
import {dispatch} from '../dispatch.js'
const props=defineProps({context:{type:Object,required:true}})
const emit=defineEmits(['close','result','busy','year'])
const request=dispatch.bind(null,ID)
const footerActions=ref(null),busy=ref(false)
</script>
<template>
  <UiDialog :model-value="true" :busy="busy" title="获取在线元数据" dialog-class="organizer-dialog bounded-confirm-dialog" @update:model-value="v=>{if(!v)emit('close')}">
    <MetadataPanel :context="props.context" :request="request" :footer-actions="footerActions" @close="emit('close')" @result="emit('result',$event)" @busy="value=>{busy=value;emit('busy',value)}" @year="emit('year',$event)"/>
    <template #footer><div ref="footerActions" style="display:contents"/></template>
  </UiDialog>
</template>

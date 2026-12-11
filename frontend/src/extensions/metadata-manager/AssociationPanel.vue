<script setup>
import {ref} from 'vue'
import UiDialog from '../../components/ui/UiDialog.vue'
import MetadataPanel from '../shared/catalog/MetadataPanel.vue'
const props=defineProps({context:{type:Object,required:true}})
const emit=defineEmits(['result','close'])
const headerActions=ref(null)
</script>
<template>
  <UiDialog :model-value="true" title="平台商品关联" dialog-class="organizer-dialog" @update:model-value="value=>{if(!value)emit('close')}">
    <template #header-actions><span ref="headerActions" class="association-header-actions"/></template>
    <MetadataPanel :context="{...props.context,field:'identifiers'}" :header-actions="headerActions" @result="emit('result',$event)" @close="emit('close')"/>
  </UiDialog>
</template>
<style scoped>
.association-header-actions{display:flex;align-items:center;flex:none}
</style>

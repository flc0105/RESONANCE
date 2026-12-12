<script setup>
import {ID} from './index.js'
import MetadataPanel from '../shared/catalog/MetadataPanel.vue'
import {dispatch} from '../dispatch.js'
const props=defineProps({context:{type:Object,required:true}})
const emit=defineEmits(['close','result','busy','year'])
const request=dispatch.bind(null,ID)
</script>
<template>
  <MetadataPanel :context="props.context" :request="request" @close="emit('close')" @result="emit('result',$event)" @busy="emit('busy',$event)" @year="emit('year',$event)"/>
</template>

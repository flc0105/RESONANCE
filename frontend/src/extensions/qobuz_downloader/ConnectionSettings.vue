<script setup>
import {ID} from './index.js'
import {dispatch} from '../dispatch.js'
import QobuzSettings from '../shared/catalog/providers/qobuz/Settings.vue'
const emit=defineEmits(['close'])
const request=(action,params,signal)=>dispatch(ID,action,params,signal)
</script>
<template><QobuzSettings :request="request" @close="emit('close')"/></template>

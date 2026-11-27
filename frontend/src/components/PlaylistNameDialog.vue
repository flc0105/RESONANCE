<script setup>
import {ref,watch} from 'vue';import UiDialog from './ui/UiDialog.vue'
const props=defineProps({modelValue:Boolean,initial:{type:String,default:''},editing:Boolean,busy:Boolean,error:String})
const emit=defineEmits(['update:modelValue','save']);const name=ref('')
watch(()=>props.modelValue,v=>{if(v)name.value=props.initial},{immediate:true})
</script>
<template><UiDialog :model-value="modelValue" @update:model-value="emit('update:modelValue',$event)" :title="editing?'编辑歌单':'创建歌单'" description="歌单独立保存，不会修改原始音乐文件。" :busy="busy"><form class="playlist-name-form" @submit.prevent="emit('save',name.trim())"><label>歌单名称<input v-model="name" class="field" maxlength="150" placeholder="输入歌单名称" required data-autofocus :disabled="busy"></label><p v-if="error" class="error-text" role="alert">{{error}}</p><div class="ui-dialog-actions"><button class="btn" type="button" :disabled="busy" @click="emit('update:modelValue',false)">取消</button><button class="btn primary" :disabled="busy||!name.trim()">{{busy?'保存中…':editing?'保存':'创建歌单'}}</button></div></form></UiDialog></template>

<script setup>
import {CheckCircle2,AlertCircle,ArrowUpRight,X} from 'lucide-vue-next'
defineProps({message:{type:String,required:true},error:Boolean,action:Object})
const emit=defineEmits(['dismiss'])
</script>
<template><Transition name="toast-enter"><div v-if="message" class="toast ui-toast" :class="{'ui-toast-error':error}" role="status"><component :is="error?AlertCircle:CheckCircle2" class="ic toast-status"/><div class="toast-copy"><strong>{{message}}</strong><RouterLink v-if="action" class="toast-link" :to="action.to" @click="emit('dismiss')">{{action.label}} <ArrowUpRight class="ic"/></RouterLink></div><button type="button" class="icon-btn toast-close" aria-label="关闭通知" @click="emit('dismiss')"><X class="ic"/></button></div></Transition></template>
<style scoped>
.ui-toast{display:flex;align-items:center;gap:12px;min-width:min(280px,calc(100vw - 32px));max-width:min(420px,calc(100vw - 32px));padding:12px 14px;cursor:default;background:var(--surface);border:1px solid var(--line2);border-radius:12px;box-shadow:0 10px 32px #0004;z-index:300}.toast-status{flex:none;width:22px;height:22px;color:var(--accent)}.ui-toast-error .toast-status{color:var(--danger,#d66)}.toast-copy{flex:1;min-width:0;display:grid;gap:5px;font-size:13px;overflow-wrap:anywhere}.toast-copy strong{font-weight:600}.toast-link{display:inline-flex;align-items:center;gap:3px;width:max-content;max-width:100%;color:var(--accent);font-size:12px;font-weight:600}.toast-link .ic{width:13px;height:13px}.toast-close{flex:none;width:28px;height:28px}.toast-enter-enter-active,.toast-enter-leave-active{transition:opacity .16s,transform .16s}.toast-enter-enter-from,.toast-enter-leave-to{opacity:0;transform:translateY(8px)}
</style>

<script setup>
import {ref,watch,computed,onBeforeUnmount} from 'vue'
import {api} from '../../api'
import {humanSize,exactSize} from './format.js'
const props=defineProps({snapshot:Object});const checks=ref(null),busy=ref(false),error=ref('');let seq=0
watch(()=>props.snapshot.token,()=>{seq++;checks.value=null;busy.value=false;error.value=''})
onBeforeUnmount(()=>seq++)
const fields=computed(()=>{const i=props.snapshot.info;return [['File Size',i.size,true],['Duration (seconds)',i.duration],['Average Audio Bitrate (bps)',i.bitrate],['Audio Data Offset',i.audio_offset],['Metadata Size (excluding magic)',i.audio_offset-4,true],['Audio Frame Size',i.size-i.audio_offset,true],['Metadata SHA-256',i.metadata_sha256]]})
async function calculate(verify){const n=++seq;busy.value=true;error.value='';try{const result=await api(`/flac-manager/${props.snapshot.id}/checksums`,'POST',{token:props.snapshot.token,verify});if(n===seq)checks.value=result}catch(e){if(n===seq)error.value=e.message}finally{if(n===seq)busy.value=false}}
</script>
<template><div class="fm-tab"><p class="muted small">原始文件 · 计算数据</p><dl class="kv"><div v-for="[k,v,isSize] in fields" :key="k"><dt>{{k}}</dt><dd class="fm-hash" :title="isSize?exactSize(v):undefined">{{isSize?humanSize(v):typeof v==='number'?v.toLocaleString(undefined,{maximumFractionDigits:3}):v}}</dd></div><div><dt>File MD5</dt><dd class="fm-hash">{{checks?.file_md5||'尚未计算'}}</dd></div><div><dt>Audio Frame SHA-256</dt><dd class="fm-hash">{{checks?.audio_frame_sha256||'尚未计算'}}</dd></div><div><dt>PCM verification</dt><dd>{{checks?.verification?`${checks.verification.status} · ${checks.verification.method||''} ${checks.verification.computed||''} ${checks.verification.detail||''}`:'尚未验证'}}</dd></div></dl><div class="fm-toolbar"><button class="btn" :disabled="busy" @click="calculate(false)">计算文件 MD5 / Frame SHA-256</button><button class="btn" :disabled="busy" @click="calculate(true)">验证 PCM</button></div><p v-if="busy" class="muted">正在读取音频…</p><p v-if="error" class="error-text">{{error}}</p></div></template>

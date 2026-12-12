<script setup>
import {ID} from './index.js'
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {dispatch} from '../dispatch.js'
const props=defineProps({context:{type:Object,required:true}})
const result=ref(null),loading=ref(true),error=ref('')
let controller
async function load(){
  controller?.abort()
  const request=controller=new AbortController()
  result.value=null;loading.value=true;error.value=''
  try{
    const data=await dispatch(ID,'structure.validate',{trackId:props.context.trackId,token:props.context.token},request.signal)
    if(!request.signal.aborted)result.value=data
  }catch(e){if(!request.signal.aborted)error.value=e.message}
  finally{if(!request.signal.aborted)loading.value=false}
}
onMounted(load)
onBeforeUnmount(()=>controller?.abort())
function validationValue(check, expected=false){
 const value=expected?check.expected:check.actual
 if(!Array.isArray(value))return value??'—'
 if(check.name==='Padding length')return value.join(' / ')
 if(value.every(Array.isArray))return value.map(sequence=>sequence.join(' → ')).join(' / ')
 return value.join(' → ')
}
</script>
<template><div class="fm-tab"><p v-if="loading" class="muted" role="status">正在读取…</p><div v-else-if="error"><p class="error-text" role="alert">{{error}}</p><button class="btn" type="button" @click="load">重试</button></div><template v-else-if="result"><template v-if="result.applicable"><div class="fm-validation-summary"><strong>mora</strong><span class="pill fm-result" :class="result.passed===true?'passed':result.passed===false?'failed':'unknown'">{{result.passed===true?'PASS':result.passed===false?'FAIL':'N/A'}}</span></div><ul class="fm-validation">
    <li v-for="c in result.checks" :key="c.name" class="fm-validation-item">
      <div class="fm-validation-heading"><span>{{c.name}}</span><span class="pill fm-result" :class="c.passed===true?'passed':c.passed===false?'failed':'unknown'">{{c.passed===true?'PASS':c.passed===false?'FAIL':'N/A'}}</span></div>
      <div v-if="c.passed===false" class="fm-validation-values"><p><span class="muted">Actual:</span> {{validationValue(c)}}</p><p><span class="muted">Expected:</span> {{validationValue(c,true)}}</p></div>
    </li>
  </ul></template><p v-else class="muted">未匹配 mora Marker。</p><p class="muted small">检查针对磁盘中的原始文件，保存后刷新结果。</p></template></div></template>

<script setup>
import {computed} from 'vue'
import {ChevronLeft,ChevronRight} from 'lucide-vue-next'
const props=defineProps({page:{type:Number,required:true},pages:{type:Number,required:true},disabled:Boolean,variant:{type:String,default:'text'},numbered:Boolean})
const emit=defineEmits(['change'])
const numbers=computed(()=>{
  if(!props.numbered)return []
  const last=props.pages,now=props.page
  const pages=[...new Set([1,last,...[now-1,now,now+1].filter(n=>n>0&&n<=last)])].sort((a,b)=>a-b)
  return pages.flatMap((n,i)=>i&&n-pages[i-1]>1?[`gap-${n}`,n]:[n])
})
function go(page){if(!props.disabled&&page>=1&&page<=props.pages&&page!==props.page)emit('change',page)}
</script>
<template>
  <div>
    <slot name="prefix"/>
    <button v-if="variant==='icon'" class="icon-btn" title="上一页" aria-label="上一页" :disabled="disabled||page<=1" @click="go(page-1)"><ChevronLeft class="ic"/></button>
    <button v-else class="btn" :disabled="disabled||page<=1" @click="go(page-1)">上一页</button>
    <template v-if="numbered"><template v-for="n in numbers" :key="n"><span v-if="typeof n==='string'" class="ui-page-gap">…</span><button v-else class="btn ui-page-number" :class="{primary:n===page}" :disabled="disabled" :aria-current="n===page?'page':undefined" :aria-label="`第 ${n} 页`" @click="go(n)">{{n}}</button></template></template>
    <small v-else-if="variant==='icon'">{{page}} / {{pages}}</small>
    <span v-else :class="variant==='muted'?'muted small':undefined">{{page}} / {{pages}}</span>
    <button v-if="variant==='icon'" class="icon-btn" title="下一页" aria-label="下一页" :disabled="disabled||page>=pages" @click="go(page+1)"><ChevronRight class="ic"/></button>
    <button v-else class="btn" :disabled="disabled||page>=pages" @click="go(page+1)">下一页</button>
  </div>
</template>

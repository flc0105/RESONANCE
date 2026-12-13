<script setup>
import {ref,computed,nextTick,onBeforeUnmount,watch,useId} from 'vue'
import {ChevronDown,Check} from 'lucide-vue-next'
defineOptions({inheritAttrs:false})
const props=defineProps({modelValue:[String,Number],options:{type:Array,default:()=>[]},disabled:Boolean,compact:Boolean,id:String,ariaLabel:String,placeholder:{type:String,default:'请选择'}})
const emit=defineEmits(['update:modelValue'])
const uid=useId(),listId=uid+'-options',trigger=ref(null),popup=ref(null),opened=ref(false),active=ref(-1),position=ref({}),popupTarget=ref('body')
const selected=computed(()=>props.options.find(x=>x.value===props.modelValue))
const enabled=computed(()=>props.options.map((x,i)=>x.disabled?-1:i).filter(i=>i>=0))
let search='',lastType=0
function place(){
  if(!trigger.value)return
  const rect=trigger.value.getBoundingClientRect(),vw=document.documentElement.clientWidth,vh=window.innerHeight
  const width=Math.min(Math.max(rect.width,props.compact?160:180),vw-16)
  const below=vh-rect.bottom-12,above=rect.top-12,up=below<Math.min(220,props.options.length*36+12)&&above>below
  position.value={left:Math.max(8,Math.min(rect.left,vw-width-8))+'px',width:width+'px',maxHeight:Math.max(48,Math.min(280,up?above:below))+'px',...(up?{bottom:vh-rect.top+5+'px'}:{top:rect.bottom+5+'px'})}
}
function outside(e){if(!trigger.value?.contains(e.target)&&!popup.value?.contains(e.target))close(false)}
function scrolled(e){if(!popup.value?.contains(e.target))place()}
function listen(on){const method=on?'addEventListener':'removeEventListener';document[method]('pointerdown',outside,true);window[method]('resize',place);window[method]('scroll',scrolled,true)}
function close(restore=true){if(!opened.value)return;opened.value=false;listen(false);if(restore)nextTick(()=>trigger.value?.focus({preventScroll:true}))}
async function open(){if(props.disabled||!enabled.value.length||opened.value)return;active.value=enabled.value.includes(props.options.indexOf(selected.value))?props.options.indexOf(selected.value):enabled.value[0];search='';popupTarget.value=trigger.value?.closest('dialog[open]')||'body';place();opened.value=true;listen(true);await nextTick();if(opened.value){popup.value?.focus({preventScroll:true});reveal()}}
function reveal(){nextTick(()=>popup.value?.querySelector('[data-active="true"]')?.scrollIntoView({block:'nearest'}))}
function choose(i){const option=props.options[i];if(!option||option.disabled)return;emit('update:modelValue',option.value);close()}
function step(n){const a=enabled.value;if(!a.length)return;const at=a.indexOf(active.value);active.value=a[Math.max(0,Math.min(a.length-1,at+n))];reveal()}
function triggerKey(e){if(!e.defaultPrevented&&['ArrowDown','ArrowUp','Home','End'].includes(e.key)){e.preventDefault();open();if(e.key==='Home')active.value=enabled.value[0];if(e.key==='End')active.value=enabled.value.at(-1);reveal()}}
function key(e){
  if(e.key==='Tab'){close(false);trigger.value?.focus({preventScroll:true});return}
  if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close();return}
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();step(e.key==='ArrowDown'?1:-1)}
  else if(e.key==='Home'||e.key==='End'){e.preventDefault();active.value=e.key==='Home'?enabled.value[0]:enabled.value.at(-1);reveal()}
  else if(e.key==='Enter'||e.key===' '){e.preventDefault();choose(active.value)}
  else if(e.key.length===1&&!e.ctrlKey&&!e.metaKey&&!e.altKey){const now=Date.now();search=(now-lastType>700?'':search)+e.key.toLocaleLowerCase();lastType=now;const match=enabled.value.find(i=>String(props.options[i].label).toLocaleLowerCase().startsWith(search));if(match!==undefined){active.value=match;reveal()}}
}
watch(()=>props.disabled,v=>{if(v)close(false)})
onBeforeUnmount(()=>listen(false))
</script>
<template>
  <button v-bind="$attrs" :id="id" ref="trigger" type="button" class="ui-select" :class="{'ui-select-compact':compact,'ui-select-open':opened}" :disabled="disabled" :aria-label="ariaLabel" aria-haspopup="listbox" :aria-expanded="opened" :aria-controls="[$attrs['aria-controls'],opened?listId:null].filter(Boolean).join(' ')||undefined" @click="opened?close():open()" @keydown="triggerKey"><span>{{selected?.label||placeholder}}</span><ChevronDown class="ic ui-select-chevron"/></button>
  <Teleport :to="popupTarget">
    <div v-if="opened" :id="listId" ref="popup" class="ui-select-popup" :style="position" role="listbox" :aria-label="ariaLabel||'选项'" :aria-activedescendant="active>=0?listId+'-'+active:undefined" tabindex="-1" @keydown="key">
      <div v-for="(option,i) in options" :id="listId+'-'+i" :key="option.value" role="option" :aria-selected="option.value===modelValue" :aria-disabled="!!option.disabled" :data-active="active===i" class="ui-select-option" @pointermove="!option.disabled&&(active=i)" @pointerdown.prevent @click="choose(i)"><span>{{option.label}}</span><Check v-if="option.value===modelValue" class="ic"/></div>
    </div>
  </Teleport>
</template>

<script setup>
const props=defineProps({items:{type:Array,required:true},modelValue:{type:String,required:true},idPrefix:{type:String,required:true},label:{type:String,required:true},disabled:Boolean})
const emit=defineEmits(['update:modelValue'])
function selectTab(id){if(!props.disabled)emit('update:modelValue',id)}
function tabKey(event,index){
  const count=props.items.length
  const next=({ArrowLeft:(index+count-1)%count,ArrowRight:(index+1)%count,Home:0,End:count-1})[event.key]
  if(next===undefined||props.disabled||!count)return
  event.preventDefault();selectTab(props.items[next].id);event.currentTarget.parentElement.children[next]?.focus()
}
</script>
<template>
  <div class="ui-tabs" role="tablist" :aria-label="label">
    <button v-for="(item,index) in items" :key="item.id" :id="idPrefix+'-tab-'+item.id" type="button" class="ui-tab" role="tab" :aria-selected="modelValue===item.id" :aria-controls="idPrefix+'-panel-'+item.id" :tabindex="modelValue===item.id?0:-1" :disabled="disabled" @click="selectTab(item.id)" @keydown="tabKey($event,index)">{{item.label}}</button>
  </div>
</template>
<style scoped>
.ui-tabs{display:flex;gap:0;align-items:stretch;min-width:0;overflow-x:auto}.ui-tab{flex:0 0 auto;min-height:42px;padding:0 12px;border:0;border-bottom:2px solid transparent;border-radius:0;background:transparent;color:var(--muted);font-size:13px;white-space:nowrap;cursor:pointer}.ui-tab[aria-selected=true]{color:var(--text);font-weight:600;border-bottom-color:var(--accent)}.ui-tab:hover:not(:disabled){color:var(--text)}.ui-tab:focus-visible{outline:2px solid var(--accent);outline-offset:-3px}.ui-tab:disabled{opacity:.55;cursor:default}@media(max-width:480px){.ui-tab{padding:0 7px;font-size:12px;min-height:40px}}
</style>

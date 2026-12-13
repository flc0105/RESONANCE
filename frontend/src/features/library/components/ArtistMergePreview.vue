<script setup>
import Cover from './Cover.vue'
import UiSelect from '../../../shared/ui/UiSelect.vue'
const props=defineProps({plan:Object,choices:Object,busy:Boolean}),emit=defineEmits(['update:choices'])
const candidates=g=>[...(g.destination?[g.destination]:[]),...g.sources]
const imageOptions=g=>candidates(g).filter(r=>r.artwork_key)
const artwork=g=>props.choices[g.target]?.artwork??g.artwork
const presentationOptions=g=>{const key=candidates(g).find(r=>r.id===artwork(g))?.artwork_key??null;return candidates(g).filter(r=>r.presentation&&r.presentation.artwork_key===key)}
const presentation=g=>props.choices[g.target]?.presentation??(props.choices[g.target]?.artwork?presentationOptions(g).find(r=>g.contributors.includes(r.id))?.id??presentationOptions(g)[0]?.id:g.presentation)
function choose(g,key,value){const choice={...props.choices[g.target],[key]:Number(value)};if(key==='artwork')delete choice.presentation;emit('update:choices',{...props.choices,[g.target]:choice})}
const options=rows=>rows.map(r=>({value:String(r.id),label:r.name}))
</script>
<template>
  <div v-if="plan" class="artist-merge-preview">
    <section v-for="g in plan.groups" :key="g.target" class="artist-merge-group">
      <strong>{{g.sources.map(r=>r.name).join('、')}} → {{g.target}}</strong>
      <div v-for="r in candidates(g)" :key="r.id" class="artist-merge-person">
        <Cover class="artist-merge-photo" :cover="r.artwork_key?'artist-'+r.artwork_key:null"/>
        <div><span>{{r.name}} <small class="muted">{{r.tracks}} 首曲目</small></span><small class="muted">{{r.artwork_key?'自定义头像':'无自定义头像'}}{{r.presentation?' · 有展示设置':''}}{{r.pinned?' · 艺术家置顶':''}}{{r.composer_pinned?' · 作曲家置顶':''}}</small></div>
      </div>
      <label v-if="new Set(imageOptions(g).map(r=>r.artwork_key)).size>1 || (!artwork(g)&&imageOptions(g).length)" class="artist-merge-choice"><span>保留头像</span><UiSelect :model-value="String(artwork(g))" :options="options(imageOptions(g))" :disabled="busy" @update:model-value="choose(g,'artwork',$event)"/></label>
      <p v-else-if="artwork(g)" class="muted small">复用 {{candidates(g).find(r=>r.id===artwork(g))?.name}} 的头像</p>
      <label v-if="presentationOptions(g).length>1" class="artist-merge-choice"><span>保留展示设置</span><UiSelect :model-value="String(presentation(g))" :options="options(presentationOptions(g))" :disabled="busy" @update:model-value="choose(g,'presentation',$event)"/></label>
      <p v-else-if="presentationOptions(g).length" class="muted small">继承 {{presentationOptions(g)[0].name}} 的展示设置</p>
      <p class="muted small">保留原身份资料，移除别名后可恢复。</p>
    </section>
  </div>
</template>
<style scoped>
.artist-merge-preview,.artist-merge-group{display:grid;gap:8px;min-width:0}.artist-merge-group{border:1px solid var(--line);border-radius:8px;padding:10px;overflow-wrap:anywhere}.artist-merge-person{display:flex;gap:9px;align-items:center;min-width:0}.artist-merge-photo{width:40px;height:40px;flex:none;border-radius:50%}.artist-merge-person>div{display:grid;gap:3px;min-width:0}.artist-merge-choice{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.artist-merge-choice>:last-child{flex:1;min-width:120px}.artist-merge-group p{margin:0}
</style>

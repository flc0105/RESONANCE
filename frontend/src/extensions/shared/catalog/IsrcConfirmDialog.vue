<script setup>
import UiDialog from '../../../components/ui/UiDialog.vue'
defineProps({conflicts:{type:Array,required:true}})
const emit=defineEmits(['decision'])
</script>
<template>
  <UiDialog :model-value="conflicts.length>0" :title="`ISRC 不一致（${conflicts.length} 项）`" description="仍要继续使用所选商品吗？" @update:model-value="v=>{if(!v)emit('decision',false)}">
    <div class="isrc-conflicts">
      <div v-for="(t,i) in conflicts" :key="i" class="isrc-conflict">
        <strong><template v-if="t.albumTitle">{{t.albumTitle}} · </template>{{t.providerLabel||t.provider}} · {{t.disc}}-{{t.track}} {{t.title}}</strong>
        <dl><dt>标签</dt><dd>{{t.tagIsrc}}</dd><dt>平台</dt><dd>{{t.remoteIsrc}}</dd></dl>
      </div>
    </div>
    <template #footer><button type="button" class="btn" data-autofocus @click="emit('decision',false)">取消</button><button type="button" class="btn primary" @click="emit('decision',true)">继续</button></template>
  </UiDialog>
</template>
<style scoped>
.isrc-conflicts{display:grid;gap:12px;max-height:45dvh;overflow:auto}
.isrc-conflict{padding:0 0 12px;border-bottom:1px solid var(--line);font-size:13px;min-width:0;overflow-wrap:anywhere}
.isrc-conflict:last-child{padding-bottom:0;border-bottom:0}
.isrc-conflict dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:4px 12px;margin:8px 0 0;font-variant-numeric:tabular-nums}
.isrc-conflict dt{color:var(--muted)}.isrc-conflict dd{margin:0}
</style>

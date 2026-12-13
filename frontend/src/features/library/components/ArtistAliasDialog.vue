<script setup>
import {Plus,X} from 'lucide-vue-next'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import ArtistMergePreview from './ArtistMergePreview.vue'
const props=defineProps({artist:{type:Object,required:true},state:{type:Object,required:true},scanning:Boolean})
const {aliasOpen,aliasDraft,aliasInput,aliasBusy,aliasError,aliasMerges,aliasMergePlan,aliasChoices,addAlias,removeAlias,saveAliases}=props.state
</script>
<template>
<UiDialog v-model="aliasOpen" title="管理别名" :description="artist.name" :busy="aliasBusy">
    <div class="alias-editor">
      <div v-if="aliasDraft.length" class="alias-list">
        <div v-for="(alias,i) in aliasDraft" :key="alias" class="alias-chip"><span>{{alias}}</span><button type="button" class="icon-btn" :aria-label="'移除 '+alias" :disabled="aliasBusy" @click="removeAlias(i)"><X class="ic"/></button></div>
      </div>
      <div class="alias-entry"><input v-model="aliasInput" data-autofocus class="field" aria-label="别名" placeholder="输入别名" :disabled="aliasBusy" @input="aliasMerges=[];aliasMergePlan=null;aliasChoices={};aliasError=''" @keydown.enter.prevent="addAlias"><button type="button" class="btn" :disabled="aliasBusy||!aliasInput.trim()||aliasInput.trim()===artist.name||aliasDraft.includes(aliasInput.trim())" @click="addAlias"><Plus class="ic"/>添加</button></div>
      <p class="alias-hint">别名用于艺术家归类及搜索。</p>
      <ArtistMergePreview v-if="aliasMergePlan" :plan="aliasMergePlan" v-model:choices="aliasChoices" :busy="aliasBusy"/>
      <p v-if="aliasMerges.length" class="alias-hint alias-merge" role="status">{{aliasMerges.join('、')}} 已是独立艺术家。确认后将其归并到 {{artist.name}}。</p>
      <p v-if="aliasError" class="error-text" role="alert">{{aliasError}}</p>
    </div>
    <template #footer><button type="button" class="btn" :disabled="aliasBusy" @click="aliasOpen=false">取消</button><button type="button" class="btn primary" :disabled="aliasBusy||scanning" @click="saveAliases">{{aliasMerges.length?'确认归并':'保存'}}</button></template>
  </UiDialog>
</template>
<style scoped>
.alias-editor{display:grid;gap:12px;min-width:0}.alias-list{display:flex;flex-wrap:wrap;gap:8px;max-height:36dvh;overflow:auto}.alias-chip{display:inline-flex;align-items:center;gap:4px;max-width:100%;padding:3px 4px 3px 10px;border:1px solid var(--line);border-radius:6px;background:var(--surface2);font-size:13px}.alias-chip span{min-width:0;overflow-wrap:anywhere}.alias-chip .icon-btn{width:26px;height:26px;flex:none}.alias-chip .ic{width:14px;height:14px}.alias-entry{display:flex;align-items:center;gap:8px}.alias-entry .field{flex:1;min-width:0;width:0}.alias-entry .btn{flex:none}.alias-hint{color:var(--muted);font-size:12px;line-height:1.5}.alias-merge{overflow-wrap:anywhere}
</style>

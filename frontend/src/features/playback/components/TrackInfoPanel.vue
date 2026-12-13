<script setup>
import {Play} from 'lucide-vue-next'
import {quality} from '../../../shared/format/media.js'
import ArtistCredit from '../../library/components/ArtistCredit.vue'
import Cover from '../../library/components/Cover.vue'
import UiActionMenu from '../../../shared/ui/UiActionMenu.vue'
defineProps({t:{type:Object,required:true},details:Object,fields:Object,isCurrent:Boolean,infoActions:Array})
const emit=defineEmits(['play','select'])
</script>
<template><div class="info-hero"><Cover class="hero-art" :cover="t.cover"/><div><div class="eyebrow">TRACK INFORMATION</div><h1>{{t.title}}</h1><p><ArtistCredit :track="t" :live="isCurrent"/> · {{t.album}}</p><div class="info-actions"><span class="pill accent-pill">{{quality(t)}}</span><button v-if="!isCurrent" class="btn" :disabled="t.available===0" @click="emit('play')"><Play class="ic"/>播放此曲目</button><UiActionMenu v-if="infoActions.length" outlined :items="infoActions" label="更多操作" @select="emit('select',$event)"/></div></div></div><div class="panel"><div class="panel-title">基础元数据</div><dl class="kv"><div v-for="(v,k) in fields" :key="k"><dt>{{k}}</dt><dd><ArtistCredit v-if="v&&(k==='艺术家'||k==='专辑艺术家')" :track="t" :primary="k==='专辑艺术家'" :live="isCurrent"/><template v-else>{{v===0?0:v||'—'}}</template></dd></div></dl></div><div v-if="details?.tags" class="panel"><div class="panel-title">原始标签</div><dl class="kv"><div v-for="(row,i) in details.tags" :key="i"><dt>{{row[0]}}</dt><dd>{{row[1]}}</dd></div></dl></div></template>

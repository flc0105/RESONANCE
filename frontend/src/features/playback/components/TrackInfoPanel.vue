<script setup>
import {Play} from 'lucide-vue-next'
import {quality} from '../../../shared/format/media.js'
import ArtistCredit from '../../library/components/ArtistCredit.vue'
import Cover from '../../library/components/Cover.vue'
import UiActionMenu from '../../../shared/ui/UiActionMenu.vue'
defineProps({t:{type:Object,required:true},details:Object,fields:Object,isCurrent:Boolean,infoActions:Array,albumTarget:String})
const emit=defineEmits(['play','select'])
</script>
<template><div class="info-hero"><Cover class="hero-art" :cover="t.cover"/><div><div class="eyebrow">TRACK INFORMATION</div><h1>{{t.title}}</h1><p class="info-meta"><ArtistCredit :track="t" :live="isCurrent"/> · <RouterLink v-if="albumTarget" class="album-credit-link" :to="albumTarget">{{t.album}}</RouterLink><template v-else>{{t.album}}</template> <span class="pill accent-pill info-quality">{{quality(t)}}</span></p><div v-if="!isCurrent||infoActions.length" class="info-actions"><button v-if="!isCurrent" class="btn" :disabled="t.available===0" @click="emit('play')"><Play class="ic"/>播放此曲目</button><UiActionMenu v-if="infoActions.length" outlined :items="infoActions" label="更多操作" @select="emit('select',$event)"/></div></div></div><div class="panel"><div class="panel-title">基础元数据</div><dl class="kv"><div v-for="(v,k) in fields" :key="k"><dt>{{k}}</dt><dd><ArtistCredit v-if="v&&(k==='艺术家'||k==='专辑艺术家')" :track="t" :primary="k==='专辑艺术家'" :live="isCurrent"/><template v-else>{{v===0?0:v||'—'}}</template></dd></div></dl></div><div v-if="details?.tags" class="panel"><div class="panel-title">原始标签</div><dl class="kv"><div v-for="(row,i) in details.tags" :key="i"><dt>{{row[0]}}</dt><dd>{{row[1]}}</dd></div></dl></div></template>

<style scoped>
.album-credit-link{color:inherit;font:inherit;text-decoration:none;cursor:pointer}
.album-credit-link:focus-visible{outline:2px solid var(--accent);outline-offset:2px;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:.18em}
@media(hover:hover){.album-credit-link:hover{text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:.18em;text-decoration-color:currentColor}}
.info-meta .info-quality{display:inline-block;vertical-align:middle;margin-inline-start:6px;white-space:nowrap;font-size:.72em;line-height:1.2}
</style>

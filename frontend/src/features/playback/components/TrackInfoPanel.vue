<script setup>
import AlbumCredit from '../../library/components/AlbumCredit.vue'
import TrackCollectionActions from '../../collections/components/TrackCollectionActions.vue'
import {Play} from 'lucide-vue-next'
import {quality} from '../../../shared/format/media.js'
import ArtistCredit from '../../library/components/ArtistCredit.vue'
import Cover from '../../library/components/Cover.vue'
import UiActionMenu from '../../../shared/ui/UiActionMenu.vue'
defineProps({t:{type:Object,required:true},details:Object,fields:Object,isCurrent:Boolean,infoActions:Array,albumTarget:String})
const emit=defineEmits(['play','select'])
</script>
<template><div class="info-hero"><Cover class="hero-art" :cover="t.cover"/><div><div class="eyebrow">TRACK INFORMATION</div><h1>{{t.title}}</h1><p class="info-meta"><ArtistCredit :track="t" :live="isCurrent"/> · <AlbumCredit :name="t.album" :to="albumTarget"/> <span class="pill accent-pill info-quality">{{quality(t)}}</span></p><div v-if="!isCurrent||infoActions.length" class="info-actions"><button v-if="!isCurrent" class="btn" :disabled="t.available===0" @click="emit('play')"><Play class="ic"/>播放此曲目</button><TrackCollectionActions :track="t" compact only="favorite"/><UiActionMenu v-if="infoActions.length" outlined :items="infoActions" label="更多操作" @select="emit('select',$event)"/></div></div></div><div class="panel"><div class="panel-title">基础元数据</div><dl class="kv"><div v-for="(v,k) in fields" :key="k"><dt>{{k}}</dt><dd><ArtistCredit v-if="v&&(k==='艺术家'||k==='专辑艺术家')" :track="t" :primary="k==='专辑艺术家'" :live="isCurrent"/><AlbumCredit v-else-if="v&&k==='专辑'" :name="v" :to="albumTarget"/><template v-else>{{v===0?0:v||'—'}}</template></dd></div></dl></div><div v-if="details?.tags" class="panel"><div class="panel-title">原始标签</div><dl class="kv"><div v-for="(row,i) in details.tags" :key="i"><dt>{{row[0]}}</dt><dd>{{row[1]}}</dd></div></dl></div></template>

<style scoped>
.kv dd{white-space:pre-wrap}
.info-meta .info-quality{display:inline-block;vertical-align:middle;margin-inline-start:6px;white-space:nowrap;font-size:.72em;line-height:1.2}
.info-actions :deep(.favorite-action){width:36px;height:34px;border:1px solid var(--line2);border-radius:8px}
</style>

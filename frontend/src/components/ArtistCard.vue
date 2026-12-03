<script setup>
import {Star} from 'lucide-vue-next'
import Cover from './Cover.vue'
import ArtistActions from './ArtistActions.vue'
import UiActionMenu from './ui/UiActionMenu.vue'
defineProps({artist:{type:Object,required:true}})
defineEmits(['changed'])
</script>
<template>
  <ArtistActions :artist="artist" @changed="$emit('changed')" v-slot="{actions,select,busy}">
  <RouterLink class="artist-card" :to="{path:'/artists/'+artist.id,query:$route.query.scope==='all'?{scope:'all'}:{}}">
    <UiActionMenu :items="actions" :disabled="busy" label="头像操作" @select="select">
      <template #context><span class="artist-avatar"><Cover :cover="artist.cover" :alt="artist.name"/><span v-if="artist.pinned" class="artist-pin" title="已置顶" role="img" aria-label="已置顶"><Star :size="13" :stroke-width="1.6" fill="currentColor" aria-hidden="true"/></span></span></template>
    </UiActionMenu>
    <h2>{{artist.name}}</h2><p>{{artist.count}} 首曲目</p>
  </RouterLink>
  </ArtistActions>
</template>
<style scoped>
.artist-avatar{position:relative;display:block;max-width:145px;margin:auto}
.artist-pin{position:absolute;right:3%;bottom:3%;display:grid;place-items:center;width:25px;height:25px;border:2px solid var(--surface);border-radius:50%;background:var(--accent);color:var(--surface);box-shadow:0 2px 6px #0003;pointer-events:none}
html[data-theme="light"] .artist-pin{border-color:var(--accent)}
@media(max-width:740px){.artist-avatar{max-width:110px}.artist-pin{width:23px;height:23px}}
</style>

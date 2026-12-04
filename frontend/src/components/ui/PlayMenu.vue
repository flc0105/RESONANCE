<script setup>
import {Play,ChevronDown,Shuffle} from 'lucide-vue-next'
import UiActionMenu from './UiActionMenu.vue'
defineProps({disabled:Boolean})
const emit=defineEmits(['play','shuffle'])
const actions=[{key:'shuffle',label:'随机播放',icon:Shuffle}]
</script>
<template>
  <div class="btn primary play-split" :class="{'is-disabled':disabled}" role="group" aria-label="播放操作">
    <button type="button" class="play-split-main" :disabled="disabled" @click="emit('play')"><Play class="ic"/><span>播放</span></button>
    <span class="play-split-menu"><UiActionMenu :icon="ChevronDown" :items="actions" :disabled="disabled" label="播放选项" @select="emit('shuffle')"/></span>
  </div>
</template>
<style scoped>
.play-split{
  height:36px;
  display:inline-flex;
  align-items:stretch;
  flex:none;
  gap:0;
  padding:0;
  border:0;
  border-radius:var(--radius);
  overflow:hidden;
  cursor:default;
}
.play-split .play-split-main,
.play-split .play-split-menu :deep(.icon-btn){
  display:inline-flex;
  align-items:center;
  justify-content:center;
  height:100%;
  appearance:none;
  -webkit-appearance:none;
  -webkit-tap-highlight-color:transparent;
  border:0;
  border-radius:0;
  margin:0;
  background:transparent;
  color:inherit;
  font:inherit;
  cursor:pointer;
  box-shadow:none;
  transform:none;
  transition:background-color .12s ease;
}
.play-split .play-split-main{gap:7px;padding:0 10px 0 13px}
.play-split-main span{white-space:nowrap}
.play-split-menu{display:flex;align-items:stretch;flex:none}
.play-split-menu :deep(.action-menu-anchor){display:flex;align-items:stretch;height:100%}
.play-split .play-split-menu :deep(.icon-btn){width:25.6px;padding:0}
.play-split .play-split-menu :deep(.icon-btn .ic){width:15px;height:15px}
/* The two hit areas share a single surface, without a rule or inset hover tiles. */
@media(hover:hover) and (pointer:fine){
  .play-split .play-split-main:not(:disabled):hover,
  .play-split .play-split-menu :deep(.icon-btn:not(:disabled):hover){background-color:rgba(0,0,0,.16)}
}
.play-split .play-split-menu :deep(.icon-btn[aria-expanded="true"]){background-color:rgba(0,0,0,.19)}
.play-split .play-split-menu :deep(.icon-btn[aria-expanded="true"] .ic){transform:rotate(180deg)}
.play-split .play-split-main:not(:disabled):active,
.play-split .play-split-menu :deep(.icon-btn:not(:disabled):active){background-color:rgba(0,0,0,.24)}
.play-split .play-split-main:focus-visible,
.play-split .play-split-menu :deep(.icon-btn:focus-visible){outline:2px solid currentColor;outline-offset:-4px}
.play-split.is-disabled{opacity:.45}
.play-split .play-split-main:disabled,
.play-split .play-split-menu :deep(.icon-btn:disabled){cursor:default;opacity:1}
@media(max-width:740px){
  .play-split .play-split-main{padding:0 8px 0 10px;gap:6px}
  .play-split .play-split-menu :deep(.icon-btn){width:25.6px}
}
@media(prefers-reduced-motion:reduce){
  .play-split .play-split-main,.play-split .play-split-menu :deep(.icon-btn){transition:none}
}
</style>

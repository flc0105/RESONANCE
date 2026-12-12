<script setup>
import {ProductMatch} from './contracts.js'
defineProps({item:{type:Object,required:true},descriptor:{type:Object,required:true},detail:Boolean})
function explicitAudioSpec(item){
  const rate=Number(item.rate)>0?`${item.rate} Hz`:'采样率未知'
  if(item.codec==='AAC-LC')return [`AAC-LC${Number(item.bitrate)>0?` ${Math.round(item.bitrate/1000)} kbps`:''}`,rate].join(' / ')
  const bits=Number(item.bits)>0?`${item.bits} bit`:'位深未知'
  const codec=Object.hasOwn(item,'codec')?(item.codec||'格式未知')+' ':''
  return [codec+bits,rate].join(' / ')
}
function catalogAudioSpec(item){
  if(Array.isArray(item.audioQuality)&&item.audioQuality.length)return item.audioQuality.join(' · ')
  const parts=[Number(item.bits)>0?`${item.bits} bit`:'',Number(item.rate)>0?`${item.rate} Hz`:''].filter(Boolean)
  return [item.codec||'',parts.join(' / ')].filter(Boolean).join(' ')
}
function matchLabel(item){return item.match===ProductMatch.EXACT?'Exact Match':item.match===ProductMatch.BEST_GUESS?'Best Guess':''}
</script>
<template>
  <div :class="detail?'org-product-head':'org-product-summary'">
    <strong class="org-product-title"><span><template v-if="detail">{{item.artist}} — {{item.title}}</template><template v-else>{{item.title}} · {{item.artist}}</template></span><small v-if="matchLabel(item)" class="pill org-match-tag" :class="{'org-match-exact':item.match===ProductMatch.EXACT}">{{matchLabel(item)}}</small></strong>
    <slot v-if="detail" name="actions"/>
  </div>
  <template v-if="detail">
    <span>{{descriptor.dateLabel||'发行日期'}}：{{item.date||'—'}}</span>
    <template v-if="descriptor.audioDetails"><small class="muted">Catalog：{{(item.catalog??item.catalogs.join(' / '))||'—'}}</small><small class="muted">{{item.tracks}} 首 · {{explicitAudioSpec(item)}}</small></template>
    <small v-else class="muted">Album ID：{{item.catalogs.join(' / ')}} · {{item.tracks}} 首</small>
  </template>
  <small v-else class="muted">{{item.catalog||'—'}} · {{item.tracks||'—'}} 首 · {{descriptor.audioDetails?explicitAudioSpec(item):item.date||'—'}}</small>
  <small v-if="!descriptor.audioDetails&&catalogAudioSpec(item)" class="muted">{{catalogAudioSpec(item)}}</small>
  <small v-if="item.upc" class="muted">UPC：{{item.upc}}</small>
  <small v-if="item.firstIsrc" class="muted">首曲 ISRC：{{item.firstIsrc}}</small>
</template>
<style scoped>
.org-product-summary{display:contents}
.org-product-title{display:flex;align-items:center;gap:6px;min-width:0}
.org-product-title>span{min-width:0;overflow-wrap:anywhere}
.org-match-tag{display:inline-block;flex:none;margin:0;font-size:11px;white-space:nowrap}
.org-match-tag.org-match-exact{color:var(--green);border-color:color-mix(in srgb,var(--green) 35%,var(--line));background:color-mix(in srgb,var(--green) 12%,var(--surface))}
.org-product-head{display:flex;align-items:center;gap:8px;justify-content:space-between;flex-wrap:nowrap}
.org-product-head>strong{flex:1;min-width:0}
</style>

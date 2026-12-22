<script setup>
import ArtistCredit from '../../library/components/ArtistCredit.vue'
import {browseLocation} from '../../library/browse-state.js'
import PlaybackBackdrop from './PlaybackBackdrop.vue'
import {coverBlur} from '../../../shared/styles/theme'
defineProps({t:{type:Object,required:true},creditRows:{type:Array,required:true},details:Object,err:String,composerLink:{type:Function,required:true}})
</script>
<template>
  <div class="credits-stage" :class="{'with-cover-blur':coverBlur&&t.cover}">
    <PlaybackBackdrop v-if="coverBlur&&t.cover" :cover="t.cover"/>
    <div :key="t.id" class="credits-scroll" data-more-scroll>
      <div class="credits-content">
        <h1>Track Credits</h1>
        <dl v-if="creditRows.length" class="credit-list">
          <template v-for="([role,values,browseField],index) in creditRows" :key="index">
            <dt>{{role}}</dt>
            <dd>
              <ArtistCredit v-if="role==='Primary Artist'&&!browseField&&values.join(' / ')===t.albumartist" :track="t" primary/>
              <template v-else>
                <div v-for="(value,i) in values" :key="i">
                  <RouterLink v-if="role==='Composer'&&composerLink(value)" class="artist-credit-link" :to="'/composers/'+composerLink(value)" @click.stop>{{value}}</RouterLink>
                  <RouterLink v-else-if="browseField" class="album-credit-link" :to="browseLocation(browseField,value)" @click.stop>{{value}}</RouterLink>
                  <template v-else>{{value}}</template>
                </div>
              </template>
            </dd>
          </template>
        </dl>
        <p v-else-if="!creditRows.length&&!details&&!err" class="muted">正在加载…</p>
        <p v-else-if="!creditRows.length&&!err" class="muted">暂无署名信息</p>
      </div>
    </div>
  </div>
</template>
<style scoped>
.credits-stage{position:relative;isolation:isolate;height:100%;overflow:hidden}
.credits-scroll{height:100%;overflow:auto;overscroll-behavior:contain;display:flex;flex-direction:column;align-items:center;padding:32px 16px;box-sizing:border-box}
.credits-content{width:min(100%,640px);padding:24px 0;min-width:0;flex:none;margin-block:auto}
.credits-content h1{text-align:center;font-size:clamp(23px,3vw,32px);margin:0 0 36px}
.credits-content>p{text-align:center}
.credit-list{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.7fr);gap:16px 24px;font-size:16px;line-height:1.55;margin:0}
.credit-list dt{text-align:right;color:var(--muted);overflow-wrap:anywhere}
.credit-list dd{margin:0;min-width:0;overflow-wrap:anywhere}
.credit-list dd>div+div{margin-top:4px}
.credit-list :deep(a){color:var(--accent)}
@media(max-width:480px){.credits-scroll{padding:24px 8px 32px}.credit-list{gap:12px;font-size:14px;grid-template-columns:minmax(0,1fr) minmax(0,1.6fr)}}
</style>

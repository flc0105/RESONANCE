<script setup>
import {Play,MicVocal,ListPlus} from 'lucide-vue-next'
import ArtistCredit from '../../library/components/ArtistCredit.vue'
import Cover from '../../library/components/Cover.vue'
import PlaybackBackdrop from './PlaybackBackdrop.vue'
import PlayerControls from './PlayerControls.vue'
import SeekBar from './SeekBar.vue'
import TrackCollectionActions from '../../collections/components/TrackCollectionActions.vue'
import {coverBlur} from '../../../shared/styles/theme'
import {quality} from '../../../shared/format/media.js'
defineProps({t:{type:Object,required:true},isCurrent:Boolean,offline:Boolean,artistCover:String,showArtistCover:Boolean,lyricsLink:[String,Object],replaceLyricsLink:Boolean})
const emit=defineEmits(['toggle-cover','play','playlist'])
</script>
<template><div class="now-stage" :class="{'with-cover-blur':coverBlur&&t.cover}"><PlaybackBackdrop v-if="coverBlur&&t.cover" :cover="t.cover"/><button v-if="artistCover" type="button" class="now-cover now-cover-toggle" :title="showArtistCover?'显示专辑封面':'显示艺术家头像'" :aria-label="showArtistCover?'显示专辑封面':'显示艺术家头像'" @click="emit('toggle-cover')"><Cover :cover="showArtistCover?artistCover:t?.cover" :alt="showArtistCover?'艺术家头像':'专辑封面'"/></button><Cover v-else class="now-cover" :cover="t?.cover"/><div class="now-body"><div class="now-title"><div class="eyebrow">{{isCurrent?'NOW PLAYING':'TRACK PREVIEW'}}</div><h1>{{t?.title}}</h1><p><ArtistCredit :track="t" :live="isCurrent"/></p><div class="quality-line"><span class="pill">{{t?.source}}</span><span class="pill accent-pill">{{quality(t)}}</span></div></div><template v-if="isCurrent"><SeekBar large/><PlayerControls large/></template><button v-else class="btn primary preview-play" :disabled="t.available===0" @click="emit('play')"><Play class="ic"/>播放此曲目</button><div class="now-actions"><RouterLink :to="lyricsLink" :replace="replaceLyricsLink"><MicVocal class="ic"/>同步歌词</RouterLink><button v-if="!offline" type="button" class="plain-button now-playlist" @click="emit('playlist')"><ListPlus class="ic"/>添加到歌单</button><TrackCollectionActions :track="t" link only="favorite"/></div></div></div></template>
<style scoped>
.now-cover-toggle{display:block;padding:0;border:0;background:transparent;cursor:pointer;overflow:hidden}
.now-cover-toggle :deep(.art){display:block;width:100%;height:100%;border-radius:inherit}
.now-cover-toggle :deep(.cover-empty){display:flex}
.now-playlist{display:inline-flex;align-items:center;gap:5px;color:inherit;font:inherit}
.with-cover-blur{position:relative;isolation:isolate}
.with-cover-blur :deep(.quality-line .pill:not(.accent-pill)){background:color-mix(in srgb,var(--surface2) 38%,transparent);border-color:color-mix(in srgb,var(--line2) 65%,transparent)}
</style>

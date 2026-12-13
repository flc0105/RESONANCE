<script setup>
import ArtistCredit from '../library/components/ArtistCredit.vue'
import {getWorkspace} from '../../app/workspace'
import {trackInfoFields} from './track-info'
import {describeSignalPath} from './audio-diagnostics'
import LyricTools from './components/LyricTools.vue'
import {useExtensions} from '../../extensions/host.js'
import {Mount} from '../../extensions/extension-contracts.js'
import {Puzzle,HardDrive,AlertCircle} from 'lucide-vue-next'
import {playbackNotice} from './playback-notice.js'
import SyncedLyricLines from './components/SyncedLyricLines.vue'
import {useSyncedLyrics,lyricSessionKey} from './synced-lyrics'
import PlaybackBackdrop from './components/PlaybackBackdrop.vue'
import QueueSummary from './components/QueueSummary.vue'
import {coverBlur} from '../../shared/styles/theme'
import {ref,computed,watch,nextTick,onMounted,onUnmounted,inject} from 'vue';import QualitySelector from './components/QualitySelector.vue';import {fileSize} from './stream-quality';import {useRoute,useRouter} from 'vue-router';import {playbackLink,playbackTarget,inspectedId,replacePlaybackLink} from './playback-context';import {FileAudio,Server,Wifi,Globe,Headphones,MicVocal,ListPlus,Heart,Languages,Trash2,Play,Pause,RefreshCw,Disc3,Info,AudioLines,ContactRound} from 'lucide-vue-next';import {usePlayer} from './player';import {useLibrary} from '../library/library';import {api} from '../../core/http/api';import {quality,time} from '../../shared/format/media.js';import Cover from '../library/components/Cover.vue';import PlayerControls from './components/PlayerControls.vue';import SeekBar from './components/SeekBar.vue';import IconButton from '../../shared/ui/IconButton.vue';import UiActionMenu from '../../shared/ui/UiActionMenu.vue';import TrackCollectionActions from '../collections/components/TrackCollectionActions.vue'
const workspace=getWorkspace(),offline=!workspace.online,homePath=workspace.homePath;const p=usePlayer(),l=useLibrary(),r=useRoute(),router=useRouter();const mode=computed(()=>r.path.slice(1));const target=computed(()=>mode.value==='queue'?null:playbackTarget(r,p.current));const explicit=computed(()=>inspectedId(r));const isCurrent=computed(()=>Boolean(target.value&&target.value===p.current?.id));const details=ref(null),err=ref(''),errCode=ref(''),translation=ref(true),isMobileLyrics=ref(matchMedia('(max-width:740px)').matches),scroller=ref(null),panel=ref(null);let serial=0;const t=computed(()=>details.value?.id===target.value?details.value:target.value===p.current?.id?p.current:null)
const notice=computed(()=>playbackNotice({error:err.value||(isCurrent.value?p.resourceError?.message||p.error||'':''),code:errCode.value||(isCurrent.value?p.resourceError?.code||'':''),unavailable:t.value?.available===0,local:offline}))
const lyricSource=computed(()=>err.value?'歌词读取失败':lyrics.value.mode==='sidecar'?'同目录 LRC':lyrics.value.mode==='directory'?'独立目录 LRC':lyrics.value.sourceLabel||(loadedLyricId.value===target.value?'未匹配歌词':'正在加载歌词'))
const lyricEmptyText=computed(()=>err.value?(notice.value?.unavailable?'音乐资源恢复连接后可重试歌词。':'歌词加载失败，请重试。'):loadedLyricId.value!==target.value?'正在加载歌词…':offline?'此曲目未下载同步歌词。':'未找到同步歌词。')
async function retryDetails(){const id=target.value;await load(true);if(target.value===id&&isCurrent.value&&p.error)p.resume()}
const lyricSession=inject(lyricSessionKey)
const {lyrics,offset,loadedLyricId,follow,active,resetLyrics,loadLyrics,applyLyricsResult:applyLyrics,adjustOffset,seekLine}=useSyncedLyrics({target,isCurrent,player:p,workspace,api,onError:e=>l.fail(e),session:lyricSession})
const artistCover=ref(null),showArtistCover=ref(false)
watch([target,mode],async ([id,view],_,onCleanup)=>{
  artistCover.value=null;showArtistCover.value=false
  if(offline||view!=='now-playing'||!id)return
  const controller=new AbortController()
  onCleanup(()=>controller.abort())
  try{
    const result=await api('/tracks/'+encodeURIComponent(id)+'/artist-cover','GET',undefined,controller.signal)
    if(!controller.signal.aborted&&target.value===id&&mode.value===view)artistCover.value=result.cover||null
  }catch{/* An unavailable avatar leaves the normal album cover. */}
},{immediate:true})
function toggleArtistCover(){if(mode.value==='now-playing'&&artistCover.value)showArtistCover.value=!showArtistCover.value}
async function load(force=false){
  const n=++serial,id=target.value;err.value='';errCode.value='';if(details.value?.id!==id)details.value=null
  resetLyrics();if(!id)return
  try{
    if(force===true||mode.value==='credits'||((explicit.value||mode.value==='info')&&details.value?.id!==id)){const d=await workspace.details(id,api);if(n!==serial)return;details.value=d}
    if(mode.value==='lyrics')await loadLyrics(id)
  }catch(e){if(n===serial){err.value=e.message;errCode.value=e.code||''}}
}
function applyLyricResult(data,owner){if(!target.value)return;++serial;applyLyrics(data,owner);err.value='';errCode.value=''}
watch(lyricSession.override,(value,previous)=>{if(!value&&previous?.id===target.value&&mode.value==='lyrics')load()})
function playInspected(){if(!t.value||t.value.available===0)return;p.playTrack([t.value]);router.replace({path:r.path,query:{}})}
const collectionActions=computed(()=>!offline&&t.value?[{key:'favorite',label:l.favorites.includes(t.value.id)?'取消收藏':'收藏',icon:Heart,checked:l.favorites.includes(t.value.id),disabled:!!l.favoriteBusy[t.value.id]},{key:'playlist',label:'添加至歌单',icon:ListPlus}]:[])
const lyricActions=computed(()=>[{key:'translation',label:'译文',icon:Languages,checked:translation.value},...collectionActions.value])
const infoExtensions=useExtensions()
const infoContext=computed(()=>({trackId:t.value?.id,track:t.value}))
const infoPrimaryActions=computed(()=>!offline&&t.value?infoExtensions.actions(Mount.TRACK_ACTIONS,infoContext.value).filter(a=>a.placement==='primary'):[])
const infoActions=computed(()=>[...collectionActions.value,...infoPrimaryActions.value.map(a=>({key:a.key,label:a.label,icon:a.icon==='file-audio'?FileAudio:Puzzle}))])
function collectionAction(key){
  if(offline||!t.value)return
  if(key==='favorite'&&!l.favoriteBusy[t.value.id])l.toggleFavorite(t.value.id)
  else if(key==='playlist')l.choose([t.value])
}
function lyricAction(key){if(key==='translation')translation.value=!translation.value;else collectionAction(key)}
function infoAction(key){const action=infoPrimaryActions.value.find(a=>a.key===key);if(action)infoExtensions.open(action,infoContext.value);else collectionAction(key)}

watch([target,mode,explicit],load,{immediate:true});watch(()=>l.revision,()=>{if(mode.value==='credits')load()});watch([target,mode],()=>nextTick(()=>{if(panel.value)panel.value.scrollTop=0;scroller.value?.resetScroll()}));
let lyricLayoutMedia
function lyricLayoutChanged(event){isMobileLyrics.value=event.matches;if(mode.value==='lyrics')nextTick(()=>{if(panel.value)panel.value.scrollTop=0;scroller.value?.resetScroll();scroller.value?.scroll()})}
onMounted(()=>{lyricLayoutMedia=matchMedia('(max-width:740px)');lyricLayoutMedia.addEventListener('change',lyricLayoutChanged)})
onUnmounted(()=>{++serial;lyricLayoutMedia?.removeEventListener('change',lyricLayoutChanged)})
const tabs=[['/now-playing','封面',Disc3],['/lyrics','同步歌词',MicVocal],['/credits','Track Credits',ContactRound],['/info','曲目信息',Info],['/signal','Signal Path',AudioLines]];const fields=computed(()=>trackInfoFields(t.value,l.counts[t.value?.id]||0));const resource=computed(()=>isCurrent.value?p.resource:null);const signalIcons=[FileAudio,Server,Wifi,Globe,Headphones]
const steps=computed(()=>describeSignalPath({track:t.value,resource:resource.value,player:p,isCurrent:isCurrent.value,offline}).map((step,i)=>[signalIcons[i],step.label,step.title,step.detail,step.tone]));

function composerLink(name){return !offline&&details.value?.id===target.value?details.value.composer_links?.find(link=>link.text===name)?.id:null}
const creditRows=computed(()=>{const c=details.value?.id===target.value?details.value?.credits:null;return [['Primary Artist',c?.primary_artist],['Composer',c?.composer],['Lyricist',c?.lyricist],['Arranger',c?.arranger],['Producer',c?.producer],['Record Label',c?.record_label],['Copyright',c?.copyright]].filter(([,values])=>values?.length)})
</script>
<template><section class="view runtime-view" :id="mode" :class="{'playback-view':mode!=='queue','has-resource-notice':mode!=='queue'&&!!notice}"><template v-if="mode==='queue'"><div class="section-head"><div><div class="eyebrow">PLAYBACK QUEUE</div><div class="track-heading-line"><h1>播放队列</h1><span class="track-heading-count">{{p.queue.length}} 首</span></div><p>{{p.queue.length?`当前第 ${p.index<0?0:p.queuePosition+1} 首`:'等待播放的曲目'}}</p></div><button class="btn" @click="p.reset()">清空队列</button></div><div class="queue-large"><p v-if="p.queueView[0]?.position>0" class="muted small">之前 {{p.queueView[0].position}} 首歌曲</p><div v-for="{song,i,position} in p.queueView" :key="i" class="queue-row" :class="{'playing-row':p.index===i}"><IconButton :icon="p.index===i&&p.playing?Pause:Play" :label="(p.index===i&&p.playing?'暂停 ':'播放 ')+song.title" @click="p.playQueueItem(i)"/><Cover class="tiny" :cover="song.cover"/><div><strong>{{song.title}}</strong><small><ArtistCredit :track="song" live/> · {{quality(song)}}</small></div><span>{{time(song.duration)}}</span><IconButton :icon="ChevronUp" label="上移" :disabled="position===0" @click="p.move(i,-1)"/><IconButton :icon="ChevronDown" label="下移" :disabled="position===p.queue.length-1" @click="p.move(i,1)"/><IconButton :icon="Trash2" label="移除" @click="p.remove(i)"/></div><QueueSummary :remaining="p.queueView.length?p.queue.length-p.queueView.at(-1).position-1:0" :total="p.rollingSelection?p.rollingTotal:null"/><p v-if="!p.queue.length" class="empty-state">播放队列为空</p></div></template><template v-else><div class="playback-heading"><div class="breadcrumb">PLAYBACK / <span>{{t?.title||'Now Playing'}}</span></div><nav class="playback-switcher" aria-label="播放详情"><RouterLink v-for="tab in tabs" :key="tab[0]" :to="playbackLink(r,tab[0])" :replace="replacePlaybackLink(r,playbackLink(r,tab[0]))" class="icon-btn" :title="tab[1]" :aria-label="tab[1]"><component :is="tab[2]" class="ic"/></RouterLink></nav></div><div v-if="notice" class="playback-resource-notice" role="status"><component :is="notice.unavailable?HardDrive:AlertCircle" class="ic notice-icon"/><div class="notice-copy"><strong>{{notice.title}}</strong><small>{{notice.detail}}</small></div><button type="button" class="btn" @click="retryDetails"><RefreshCw class="ic"/>重试</button></div><div ref="panel" class="playback-panel" :class="['is-'+mode,{'has-track':!!t,'is-empty':!t}]"><div v-if="!target" class="playback-placeholder empty-state"><h2>未选择曲目</h2><p>{{offline?'从下载选择一首曲目开始播放。':'从音乐库选择一首曲目开始播放。'}}</p><RouterLink class="btn primary" :to="homePath()">{{offline?'浏览下载':'浏览音乐库'}}</RouterLink></div><div v-else-if="!t" class="playback-placeholder empty-state">{{err?'曲目信息暂时不可用':'正在加载曲目…'}}</div><template v-else-if="mode==='now-playing'&&t"><div class="now-stage" :class="{'with-cover-blur':coverBlur&&t.cover}"><PlaybackBackdrop v-if="coverBlur&&t.cover" :cover="t.cover"/><button v-if="artistCover" type="button" class="now-cover now-cover-toggle" :title="showArtistCover?'显示专辑封面':'显示艺术家头像'" :aria-label="showArtistCover?'显示专辑封面':'显示艺术家头像'" @click="toggleArtistCover"><Cover :cover="showArtistCover?artistCover:t?.cover" :alt="showArtistCover?'艺术家头像':'专辑封面'"/></button><Cover v-else class="now-cover" :cover="t?.cover"/><div class="now-body"><div class="now-title"><div class="eyebrow">{{isCurrent?'NOW PLAYING':'TRACK PREVIEW'}}</div><h1>{{t?.title}}</h1><p><ArtistCredit :track="t" :live="isCurrent"/></p><div class="quality-line"><span class="pill">{{t?.source}}</span><span class="pill accent-pill">{{quality(t)}}</span></div></div><template v-if="isCurrent"><SeekBar large/><PlayerControls large/></template><button v-else class="btn primary preview-play" :disabled="t.available===0" @click="playInspected"><Play class="ic"/>播放此曲目</button><div class="now-actions"><RouterLink :to="playbackLink(r,'/lyrics')" :replace="replacePlaybackLink(r,playbackLink(r,'/lyrics'))"><MicVocal class="ic"/>同步歌词</RouterLink><button v-if="!offline" type="button" class="plain-button now-playlist" @click="l.choose([t])"><ListPlus class="ic"/>添加到歌单</button><TrackCollectionActions :track="t" link only="favorite"/></div></div></div></template><template v-else-if="mode==='lyrics'&&t">
  <div v-if="isMobileLyrics" class="lyrics-workspace" :class="{'with-cover-blur':coverBlur&&t.cover}">
    <PlaybackBackdrop v-if="coverBlur&&t.cover" :cover="t.cover"/>
    <div class="lyrics-stage">
      <div class="lyric-left">
        <Cover class="lyric-cover" :cover="t?.cover"/>
        <div class="lyric-song-text"><h1 :title="t?.title">{{t?.title}}</h1><p :title="t?.artist"><ArtistCredit :track="t" :live="isCurrent"/></p></div>
        <div class="lyric-meta-actions"><div class="quality-line"><span v-if="t?.source" class="pill">{{t.source}}</span><span class="pill">{{quality(t)}}</span></div></div>
        <button v-if="!isCurrent" class="btn primary preview-play" :disabled="t.available===0" @click="playInspected"><Play class="ic"/>播放此曲目以同步歌词</button>
        <div class="lyric-source"><MicVocal class="ic"/>{{lyricSource}}</div>
      </div>
      <div class="lyric-right"><SyncedLyricLines ref="scroller" :lines="lyrics.lines" :active="active" v-model:follow="follow" :translation="translation" :seekable="isCurrent" :empty-text="lyricEmptyText" @seek="seekLine" mobile/></div>
    </div>
    <LyricTools :track="t" floating :follow="follow" :items="lyricActions" :offset="offset" :offset-disabled="loadedLyricId!==target" @apply="applyLyricResult" @toggle-follow="follow=!follow" @select="lyricAction" @adjust-offset="adjustOffset"/>
  </div>
  <div v-else class="lyrics-stage" :class="{'with-cover-blur':coverBlur&&t.cover}"><PlaybackBackdrop v-if="coverBlur&&t.cover" :cover="t.cover"/><div class="lyric-left"><Cover class="lyric-cover" :cover="t?.cover"/><h1>{{t?.title}}</h1><p><ArtistCredit :track="t" :live="isCurrent"/></p><div class="quality-line"><span class="pill">{{t?.source}}</span><span class="pill">{{quality(t)}}</span></div><button v-if="!isCurrent" class="btn primary preview-play" :disabled="t.available===0" @click="playInspected"><Play class="ic"/>播放此曲目以同步歌词</button><div class="lyric-source"><MicVocal class="ic"/>{{lyricSource}}</div></div><div class="lyric-right"><div class="lyric-header"><span>SYNCED LYRICS</span><LyricTools :track="t" :follow="follow" :items="lyricActions" :offset="offset" :offset-disabled="loadedLyricId!==target" @apply="applyLyricResult" @toggle-follow="follow=!follow" @select="lyricAction" @adjust-offset="adjustOffset"/></div><SyncedLyricLines ref="scroller" :lines="lyrics.lines" :active="active" v-model:follow="follow" :translation="translation" :seekable="isCurrent" :empty-text="lyricEmptyText" @seek="seekLine"/></div></div>
</template><template v-else-if="mode==='credits'&&t"><div class="credits-stage" :class="{'with-cover-blur':coverBlur&&t.cover}"><PlaybackBackdrop v-if="coverBlur&&t.cover" :cover="t.cover"/><div class="credits-content"><h1>Track Credits</h1><dl v-if="creditRows.length" class="credit-list"><template v-for="([role,values]) in creditRows" :key="role"><dt>{{role}}</dt><dd><ArtistCredit v-if="role==='Primary Artist'&&values.join(' / ')===t.albumartist" :track="t" primary/><template v-else><div v-for="(value,i) in values" :key="i"><RouterLink v-if="role==='Composer'&&composerLink(value)" class="artist-credit-link" :to="'/composers/'+composerLink(value)">{{value}}</RouterLink><template v-else>{{value}}</template></div></template></dd></template></dl><p v-else-if="!details&&!err" class="muted">正在加载…</p><p v-else-if="!err" class="muted">暂无署名信息</p></div></div></template><template v-else-if="mode==='info'&&t"><div class="info-hero"><Cover class="hero-art" :cover="t.cover"/><div><div class="eyebrow">TRACK INFORMATION</div><h1>{{t.title}}</h1><p><ArtistCredit :track="t" :live="isCurrent"/> · {{t.album}}</p><div class="info-actions"><span class="pill accent-pill">{{quality(t)}}</span><button v-if="!isCurrent" class="btn" :disabled="t.available===0" @click="playInspected"><Play class="ic"/>播放此曲目</button><UiActionMenu v-if="infoActions.length" outlined :items="infoActions" label="更多操作" @select="infoAction"/></div></div></div><div class="panel"><div class="panel-title">基础元数据</div><dl class="kv"><div v-for="(v,k) in fields" :key="k"><dt>{{k}}</dt><dd><ArtistCredit v-if="v&&(k==='艺术家'||k==='专辑艺术家')" :track="t" :primary="k==='专辑艺术家'" :live="isCurrent"/><template v-else>{{v===0?0:v||'—'}}</template></dd></div></dl></div><div v-if="details?.tags" class="panel"><div class="panel-title">原始标签</div><dl class="kv"><div v-for="(row,i) in details.tags" :key="i"><dt>{{row[0]}}</dt><dd>{{row[1]}}</dd></div></dl></div></template><template v-else-if="mode==='signal'&&t"><div class="section-head"><div><div class="eyebrow">AUDIO SIGNAL PATH</div><h1>音频链路</h1><p>{{isCurrent?'查看当前播放的音频规格':offline?'已下载曲目的音频规格 · 尚未播放':'原始音频规格 · 尚未播放'}}</p></div></div><div class="signal-layout"><div class="panel signal-panel"><div v-for="(step,i) in steps" :key="i" class="signal-step"><div class="step-icon" :class="step[4]"><component :is="step[0]" class="ic"/></div><div><small>0{{i+1}} · {{step[1]}}</small><strong>{{step[2]}}</strong><p v-if="step[3]">{{step[3]}}</p></div><IconButton v-if="step[1]==='OUTPUT'&&isCurrent" class="signal-refresh" :icon="RefreshCw" label="刷新输出设备 · 下次播放前刷新" :active="p.outputProbePending" @click="p.refreshOutput()"/></div></div><div class="panel"><div class="panel-title">音质</div><QualitySelector signal-path :current="isCurrent"/><p v-if="offline" class="note-small">使用已下载文件的实际规格。</p><template v-if="resource?.stream"><dl class="kv"><div><dt>原始文件</dt><dd>{{fileSize(resource.source.size)}}</dd></div><div><dt>传输文件</dt><dd>{{fileSize(resource.stream.size)}}</dd></div><div><dt>体积变化</dt><dd>{{resource.source.size?(resource.stream.size<=resource.source.size?'减少 ':'增加 ')+Math.abs((1-resource.stream.size/resource.source.size)*100).toFixed(1)+'%':'未知'}}</dd></div><div><dt>缓存</dt><dd>{{resource.mode==='local'?'离线下载':resource.transport==='temporary'?'播放缓存':resource.mode==='transcoded'?(resource.cache_hit?'命中缓存':'已转码完成'):'无需转码'}}</dd></div></dl></template></div></div></template></div></template></section></template>

<style scoped>
.playback-resource-notice{display:flex;align-items:center;gap:12px;min-width:0;flex:none;padding:10px 14px;border:1px solid var(--line);border-radius:10px;background:var(--surface);color:var(--text);box-sizing:border-box}
.notice-icon{flex:none;color:var(--muted)}.notice-copy{display:grid;gap:4px;min-width:0;flex:1}.notice-copy strong{font-size:14px}.notice-copy small{font-size:12px;line-height:1.5;color:var(--muted);overflow-wrap:anywhere}.playback-resource-notice .btn{flex:none;white-space:nowrap}
@media(max-width:480px){.playback-resource-notice{gap:8px;padding:8px 10px}.notice-copy strong{font-size:13px}.playback-resource-notice .btn{font-size:12px;padding-inline:8px}}

.credits-stage{position:relative;isolation:isolate;min-height:100%;display:grid;place-items:center;padding:32px 16px;box-sizing:border-box}.credits-content{width:min(100%,640px);padding:24px 0;min-width:0}.credits-content h1{text-align:center;font-size:clamp(23px,3vw,32px);margin:0 0 36px}.credits-content>p{text-align:center}.credit-list{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.7fr);gap:16px 24px;font-size:16px;line-height:1.55;margin:0}.credit-list dt{text-align:right;color:var(--muted);overflow-wrap:anywhere}.credit-list dd{margin:0;min-width:0;overflow-wrap:anywhere}.credit-list dd>div+div{margin-top:4px}.credit-list :deep(.artist-credit-link){color:var(--accent)}@media(max-width:480px){.credits-stage{padding:16px 8px}.credit-list{gap:12px;font-size:14px;grid-template-columns:minmax(0,1fr) minmax(0,1.6fr)}}

.now-cover-toggle{display:block;padding:0;border:0;background:transparent;cursor:pointer;overflow:hidden}
.now-cover-toggle :deep(.art){display:block;width:100%;height:100%;border-radius:inherit}
.now-cover-toggle :deep(.cover-empty){display:flex}
.now-playlist{display:inline-flex;align-items:center;gap:5px;color:inherit;font:inherit}
.with-cover-blur{position:relative;isolation:isolate}
.with-cover-blur :deep(.quality-line .pill:not(.accent-pill)),.with-cover-blur :deep(.lyric-extension-trigger){background:color-mix(in srgb,var(--surface2) 38%,transparent);border-color:color-mix(in srgb,var(--line2) 65%,transparent)}
.with-cover-blur :deep(.lyric-extension-trigger:hover){background:color-mix(in srgb,var(--surface2) 60%,transparent)}
.lyric-header>span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.signal-step .step-icon.conversion{color:#e5b461;background:color-mix(in srgb,currentColor 12%,var(--surface));border-color:color-mix(in srgb,currentColor 45%,var(--surface))}
.signal-step .step-icon.error{color:#ef929b;background:color-mix(in srgb,currentColor 12%,var(--surface));border-color:color-mix(in srgb,currentColor 45%,var(--surface))}
:global([data-theme="light"] .signal-step .step-icon.conversion){color:#986000}
:global([data-theme="light"] .signal-step .step-icon.error){color:#b83240}
.signal-step>div:nth-child(2){flex:1;min-width:0}.signal-refresh{flex:none;margin-left:auto;align-self:center}
@media(max-width:540px){:global(.live-app .playback-panel .lyric-header){grid-template-columns:1fr;gap:6px}}
</style>

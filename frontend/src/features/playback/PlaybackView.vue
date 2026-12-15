<script setup>
import ArtistCredit from '../library/components/ArtistCredit.vue'
import {trackAlbumTarget,trackArtistTargets} from '../library/track-navigation.js'
import {getWorkspace} from '../../app/workspace'
import {trackInfoFields} from './track-info'
import LyricTools from './components/LyricTools.vue'
import {useExtensions} from '../../extensions/host.js'
import {Mount} from '../../extensions/extension-contracts.js'
import {Puzzle,HardDrive,AlertCircle} from 'lucide-vue-next'
import {playbackNotice} from './playback-notice.js'
import SyncedLyricLines from './components/SyncedLyricLines.vue'
import {useSyncedLyrics,lyricSessionKey} from './synced-lyrics'
import PlaybackBackdrop from './components/PlaybackBackdrop.vue'
import {coverBlur} from '../../shared/styles/theme'
import {ref,computed,watch,nextTick,onMounted,onUnmounted,inject} from 'vue';import {useRoute,useRouter} from 'vue-router';import {playbackLink,playbackTarget,inspectedId,replacePlaybackLink} from './playback-context';import {FileAudio,Server,Wifi,Globe,Headphones,Cpu,Volume2,AudioWaveform,MicVocal,ListPlus,Heart,Languages,Play,RefreshCw,Disc3,Info,AudioLines,ContactRound,Users} from 'lucide-vue-next';import {usePlayer} from './player';import {useLibrary} from '../library/library';import {api} from '../../core/http/api';import {quality} from '../../shared/format/media.js';import Cover from '../library/components/Cover.vue'
import NowPlayingPanel from './components/NowPlayingPanel.vue'
import PlaybackQueuePanel from './components/PlaybackQueuePanel.vue'
import TrackCreditsPanel from './components/TrackCreditsPanel.vue'
import TrackInfoPanel from './components/TrackInfoPanel.vue'
import SignalPathPanel from './components/SignalPathPanel.vue'
import {pollSignal,signalPath,canMeasureOutput,measureOutput} from './signal-observer.js'
const workspace=getWorkspace(),offline=!workspace.online,homePath=workspace.homePath;const p=usePlayer(),l=useLibrary(),r=useRoute(),router=useRouter();const mode=computed(()=>r.path.slice(1));const target=computed(()=>mode.value==='queue'?null:playbackTarget(r,p.current));const explicit=computed(()=>inspectedId(r));const isCurrent=computed(()=>Boolean(target.value&&target.value===p.current?.id));const details=ref(null),err=ref(''),errCode=ref(''),translation=ref(true),isMobileLyrics=ref(matchMedia('(max-width:740px)').matches),scroller=ref(null),panel=ref(null);let serial=0;const t=computed(()=>details.value?.id===target.value?details.value:target.value===p.current?.id?p.current:null)
const notice=computed(()=>playbackNotice({error:err.value||(isCurrent.value?p.presentation.notice?.message||p.error||'':''),code:errCode.value||(isCurrent.value?p.presentation.notice?.code||'':''),unavailable:t.value?.available===0,local:offline}))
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
const albumTarget=computed(()=>trackAlbumTarget(t.value,!offline))
const artistTargets=computed(()=>trackArtistTargets(t.value,!offline).map(part=>({...part,icon:Users})))
const infoActions=computed(()=>[...collectionActions.value.filter(a=>a.key!=='favorite'),...(albumTarget.value?[{key:'album',label:'转到专辑',icon:Disc3,to:albumTarget.value}]:[]),...artistTargets.value,...infoPrimaryActions.value.map(a=>({key:a.key,label:a.label,icon:a.icon==='file-audio'?FileAudio:Puzzle}))])
function collectionAction(key){
  if(offline||!t.value)return
  if(key==='favorite'&&!l.favoriteBusy[t.value.id])l.toggleFavorite(t.value.id)
  else if(key==='playlist')l.choose([t.value])
}
function lyricAction(key){if(key==='translation')translation.value=!translation.value;else collectionAction(key)}
function infoAction(key){const destination=infoActions.value.find(a=>a.key===key)?.to;if(destination){router.push(destination);return}const action=infoPrimaryActions.value.find(a=>a.key===key);if(action)infoExtensions.open(action,infoContext.value);else collectionAction(key)}

watch([target,mode,explicit],load,{immediate:true});watch(()=>l.revision,()=>{if(mode.value==='credits')load();else if(mode.value==='info')load(true)});watch([target,mode],()=>nextTick(()=>{if(panel.value)panel.value.scrollTop=0;scroller.value?.resetScroll()}));
let lyricLayoutMedia
function lyricLayoutChanged(event){isMobileLyrics.value=event.matches;if(mode.value==='lyrics')nextTick(()=>{if(panel.value)panel.value.scrollTop=0;scroller.value?.resetScroll();scroller.value?.scroll()})}
onMounted(()=>{lyricLayoutMedia=matchMedia('(max-width:740px)');lyricLayoutMedia.addEventListener('change',lyricLayoutChanged)})
onUnmounted(()=>{++serial;lyricLayoutMedia?.removeEventListener('change',lyricLayoutChanged)})
const tabs=[['/now-playing','封面',Disc3],['/lyrics','同步歌词',MicVocal],['/credits','Track Credits',ContactRound],['/info','曲目信息',Info],['/signal','Signal Path',AudioLines]];const fields=computed(()=>trackInfoFields(t.value,l.counts[t.value?.id]||0));const signalPending=ref(false),signalState=ref({}),signalVisible=ref(!document.hidden);let signalScope=null
const webProbePending=computed(()=>p.playbackTarget==='browser'&&signalPending.value)
const diagnostic=computed(()=>mode.value==='signal'?signalPath(p,t.value,isCurrent.value,signalState.value):{nodes:[],qualityPanel:false,transfer:null})
const outputRefreshDisabled=computed(()=>p.playbackTarget==='browser'&&(webProbePending.value||!canMeasureOutput(p.transportSnapshot())))
const outputRefreshLabel=computed(()=>p.playbackTarget==='browser'?(outputRefreshDisabled.value?'暂停后刷新输出设备':'刷新输出设备'):'刷新 Native 状态')
function clearSignalSnapshot(){
 if(signalScope){signalScope.controller.abort();signalScope.removeDeviceListener?.();signalScope=null}
 signalState.value={}
}
async function readCodecs(scope){
 if(offline||scope.codecsPending)return
 scope.codecsPending=true
 try{const result=await api('/playback/codec-diagnostics','GET',undefined,scope.controller.signal);if(signalScope===scope)signalState.value.codecs=result.codecs}catch{/* Format observations are independent of classification. */}
 finally{scope.codecsPending=false}
}
async function readWebDevice(scope){
 const revision=++scope.deviceRevision
 const value=await p.observeSignalPath(scope.controller.signal)
 if(signalScope===scope&&revision===scope.deviceRevision)signalState.value.snapshot=value
}
function startSignalSnapshot(native){
 clearSignalSnapshot()
 const controller=new AbortController(),scope={controller,native,deviceRevision:0,codecsPending:false};signalScope=scope
 void readCodecs(scope)
 if(native)scope.refresh=pollSignal(signal=>isCurrent.value&&p.playing?p.observeSignalPath(signal):null,value=>{
  if(value){signalState.value.snapshot=value;signalState.value.stale=false}
  else if(!isCurrent.value||!p.playing){signalState.value.snapshot=null;signalState.value.stale=false}
  else signalState.value.stale=true
 },controller.signal)
 else{
  const devices=navigator.mediaDevices,changed=()=>{signalState.value.probe=null;signalState.value.probeFailed=false;signalState.value.snapshot=null;void readWebDevice(scope)}
  devices?.addEventListener?.('devicechange',changed)
  scope.removeDeviceListener=()=>devices?.removeEventListener?.('devicechange',changed)
  void readWebDevice(scope)
 }
}
async function refreshSignal(){
 const scope=signalScope;if(!scope)return
 if(!Object.keys(signalState.value.codecs||{}).length)void readCodecs(scope)
 if(scope.native){void scope.refresh();return}
 if(signalPending.value||!canMeasureOutput(p.transportSnapshot()))return
 signalPending.value=true;signalState.value.probe=null;signalState.value.probeFailed=false
 const revision=scope.deviceRevision
 try{const value=await measureOutput(()=>p.transportSnapshot());if(signalScope===scope&&revision===scope.deviceRevision){if(value)signalState.value.probe=value;else signalState.value.probeFailed=true}}
 finally{signalPending.value=false}
 if(signalScope===scope&&revision===scope.deviceRevision)void readWebDevice(scope)
}
function signalVisibilityChanged(){signalVisible.value=!document.hidden}
onMounted(()=>document.addEventListener('visibilitychange',signalVisibilityChanged))
onUnmounted(()=>{document.removeEventListener('visibilitychange',signalVisibilityChanged);clearSignalSnapshot()})
watch([mode,()=>p.playbackTarget,()=>p.lifecycle,signalVisible],([view,target,lifecycle,visible])=>{
 if(view==='signal'&&lifecycle==='ready'&&visible)startSignalSnapshot(target==='native');else clearSignalSnapshot()
},{immediate:true});const signalIcons={SOURCE:FileAudio,SERVER:Server,LOCAL:Server,STREAM:Wifi,BROWSER:Globe,DECODER:Cpu,NATIVE:AudioWaveform,OUTPUT:Headphones,volume:Volume2,conversion:AudioWaveform}
const steps=computed(()=>diagnostic.value.nodes.map(step=>[signalIcons[step.icon||step.label],step.label,step.title,step.detail,step.tone,step.facts]));

function composerLink(name){return !offline&&details.value?.id===target.value?details.value.composer_links?.find(link=>link.text===name)?.id:null}
const creditRows=computed(()=>{const c=details.value?.id===target.value?details.value?.credits:null;return [['Primary Artist',c?.primary_artist],['Composer',c?.composer],['Lyricist',c?.lyricist],['Arranger',c?.arranger],['Producer',c?.producer],['Record Label',c?.record_label],['Copyright',c?.copyright]].filter(([,values])=>values?.length)})
</script>
<template><section class="view runtime-view" :id="mode" :class="{'playback-view':mode!=='queue','has-resource-notice':mode!=='queue'&&!!notice}"><template v-if="mode==='queue'"><PlaybackQueuePanel :queue-length="p.queue.length" :queue-view="p.queueView" :queue-position="p.queuePosition" :index="p.index" :playing="p.playing" :rolling-selection="!!p.rollingSelection" :rolling-total="p.rollingTotal" @reset="p.reset()" @play="(i,id)=>p.playQueueItem(i,id)" @move="(i,d,id)=>p.move(i,d,id)" @remove="(i,id)=>p.remove(i,id)"/></template><template v-else><div class="playback-heading"><div class="breadcrumb">PLAYBACK / <span>{{t?.title||'Now Playing'}}</span></div><nav class="playback-switcher" aria-label="播放详情"><RouterLink v-for="tab in tabs" :key="tab[0]" :to="playbackLink(r,tab[0])" :replace="replacePlaybackLink(r,playbackLink(r,tab[0]))" class="icon-btn" :title="tab[1]" :aria-label="tab[1]"><component :is="tab[2]" class="ic"/></RouterLink></nav></div><div v-if="notice" class="playback-resource-notice" role="status"><component :is="notice.unavailable?HardDrive:AlertCircle" class="ic notice-icon"/><div class="notice-copy"><strong>{{notice.title}}</strong><small>{{notice.detail}}</small></div><button type="button" class="btn" @click="retryDetails"><RefreshCw class="ic"/>重试</button></div><div ref="panel" :data-more-scroll="mode==='lyrics'?undefined:''" class="playback-panel" :class="['is-'+mode,{'has-track':!!t,'is-empty':!t}]"><div v-if="!target" class="playback-placeholder empty-state"><h2>未选择曲目</h2><p>{{offline?'从下载选择一首曲目开始播放。':'从音乐库选择一首曲目开始播放。'}}</p><RouterLink class="btn primary" :to="homePath()">{{offline?'浏览下载':'浏览音乐库'}}</RouterLink></div><div v-else-if="!t" class="playback-placeholder empty-state">{{err?'曲目信息暂时不可用':'正在加载曲目…'}}</div><template v-else-if="mode==='now-playing'&&t"><NowPlayingPanel :t="t" :is-current="isCurrent" :offline="offline" :artist-cover="artistCover" :show-artist-cover="showArtistCover" :lyrics-link="playbackLink(r,'/lyrics')" :replace-lyrics-link="replacePlaybackLink(r,playbackLink(r,'/lyrics'))" @toggle-cover="toggleArtistCover" @play="playInspected" @playlist="l.choose([t])"/></template><template v-else-if="mode==='lyrics'&&t">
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
</template><template v-else-if="mode==='credits'&&t"><TrackCreditsPanel :t="t" :credit-rows="creditRows" :details="details" :err="err" :composer-link="composerLink"/></template><template v-else-if="mode==='info'&&t"><TrackInfoPanel :t="t" :details="details" :fields="fields" :is-current="isCurrent" :info-actions="infoActions" :album-target="albumTarget" @play="playInspected" @select="infoAction"/></template><template v-else-if="mode==='signal'&&t"><SignalPathPanel :quality-panel="diagnostic.qualityPanel" :output-refresh-label="outputRefreshLabel" :steps="steps" :is-current="isCurrent" :offline="offline" :transfer="diagnostic.transfer" :output-probe-pending="webProbePending" :output-probe-failed="!!signalState.probeFailed" :output-refresh-disabled="outputRefreshDisabled" @refresh-output="refreshSignal"/></template></div></template></section></template>

<style scoped>
.playback-resource-notice{display:flex;align-items:center;gap:12px;min-width:0;flex:none;padding:10px 14px;border:1px solid var(--line);border-radius:10px;background:var(--surface);color:var(--text);box-sizing:border-box}
.notice-icon{flex:none;color:var(--muted)}.notice-copy{display:grid;gap:4px;min-width:0;flex:1}.notice-copy strong{font-size:14px}.notice-copy small{font-size:12px;line-height:1.5;color:var(--muted);overflow-wrap:anywhere}.playback-resource-notice .btn{flex:none;white-space:nowrap}
@media(max-width:480px){.playback-resource-notice{gap:8px;padding:8px 10px}.notice-copy strong{font-size:13px}.playback-resource-notice .btn{font-size:12px;padding-inline:8px}}

.with-cover-blur{position:relative;isolation:isolate}
.with-cover-blur :deep(.quality-line .pill:not(.accent-pill)),.with-cover-blur :deep(.lyric-extension-trigger){background:color-mix(in srgb,var(--surface2) 38%,transparent);border-color:color-mix(in srgb,var(--line2) 65%,transparent)}
.with-cover-blur :deep(.lyric-extension-trigger:hover){background:color-mix(in srgb,var(--surface2) 60%,transparent)}
.with-cover-blur :deep(.lyric-toolbar:not(.floating) :is(.lyric-follow,.lyric-favorite)){border-color:color-mix(in srgb,var(--line2) 65%,transparent)}
.with-cover-blur :deep(.lyric-toolbar:not(.floating) :is(.lyric-follow,.lyric-favorite):not(.active)){background:color-mix(in srgb,var(--surface2) 38%,transparent)}
.with-cover-blur :deep(.lyric-toolbar:not(.floating) :is(.lyric-follow,.lyric-favorite):not(.active):hover){background:color-mix(in srgb,var(--surface2) 60%,transparent)}
.lyric-header>span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
@media(max-width:540px){:global(.live-app .playback-panel .lyric-header){grid-template-columns:1fr;gap:6px}}
</style>

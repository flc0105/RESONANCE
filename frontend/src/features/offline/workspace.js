import {Download,PlayCircle,MicVocal,Ellipsis} from 'lucide-vue-next'
import {onlineWorkspace} from '../../app/workspace'
import {useOfflineAppSession} from './app-session'
import {useDownloads} from './downloads-store.js'
import DownloadDialog from './DownloadDialog.vue'
import DownloadMenuItem from './DownloadMenuItem.vue'
import CacheSettings from './CacheSettings.vue'
import {localDetails,localLyrics,localCover} from './provider'
import {offlinePaths} from './state'

const downloadEntry=['/downloads','下载',Download]
function withDownloads(groups){return groups.map(g=>g.label==='LIBRARY'?{...g,items:[...g.items,downloadEntry]}:g)}
const downloads={Dialog:DownloadDialog,MenuItem:DownloadMenuItem,Settings:CacheSettings,useActions:useDownloads}
export function createOfflineWorkspace(offline){
  const online={...onlineWorkspace,useSession:useOfflineAppSession,downloads,
    navigationGroups:withDownloads,cover:(id,local)=>local?localCover(id):onlineWorkspace.cover(id)}
  if(!offline)return online
  return {...online,online:false,homePath:()=>'/downloads',details:localDetails,lyrics:localLyrics,saveLyricOffset:null,cover:localCover,downloads:null,
    navigationGroups:groups=>withDownloads(groups).map(g=>({...g,items:g.items.filter(n=>offlinePaths.includes(n[0]))})).filter(g=>g.items.length),
    mobileNavigation:()=>[downloadEntry,['/now-playing','播放',PlayCircle],['/lyrics','歌词',MicVocal],['/menu','更多',Ellipsis]]}
}

import {getWorkspace} from './workspace'
import {House,Disc3,Users,Music,FolderTree,Database,AudioLines,MicVocal,ListMusic,Info,Settings,Ellipsis,PlayCircle,Library,Heart,Puzzle,Shapes,ContactRound,PenLine,ListFilter} from 'lucide-vue-next'
export const groups=[{label:'LIBRARY',items:[['/home','主页',House],['/albums','专辑',Disc3],['/artists','艺术家',Users],['/composers','作曲家',PenLine],['/genres','流派',Shapes],['/browse','分类浏览',ListFilter],['/tracks','曲目',Music],['/folders','文件目录',FolderTree],['/sources','音源分类',Database]]},{label:'PLAYLISTS',items:[['/playlists','我的歌单',Library],['/favorites','我的收藏',Heart]]},{label:'PLAYBACK',items:[['/now-playing','正在播放',PlayCircle],['/lyrics','同步歌词',MicVocal],['/credits','Track Credits',ContactRound],['/queue','播放队列',ListMusic]]},{label:'MANAGEMENT',items:[['/info','曲目信息',Info],['/signal','Signal Path',AudioLines],['/settings','设置',Settings]]}]
export const mobile=[['/home','音乐库',House],['/folders','目录',FolderTree],['/lyrics','歌词',MicVocal],['/menu','更多',Ellipsis]]

export function navigationGroups(pages=[]){
  const base=getWorkspace().navigationGroups?.(groups)||groups
  const items=pages.filter(page=>page.navigation&&!(page.contextKeys||[]).length).map(page=>[page.path,page.label,Puzzle])
  return items.length?[...base,{label:'EXTENSIONS',items}]:base
}
export function mobileNavigation(){return getWorkspace().mobileNavigation?.(mobile)||mobile}

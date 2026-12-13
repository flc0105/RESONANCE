import {useAppSession} from './session/app-session'
import {readOnlineLyrics,saveOnlineLyricOffset} from '../features/playback/lyrics-resource'

export const onlineWorkspace={
  online:true,
  homePath:()=>'/home',
  useSession:useAppSession,
  details:(id,api)=>api('/tracks/'+encodeURIComponent(id)),
  lyrics:readOnlineLyrics,
  saveLyricOffset:saveOnlineLyricOffset,
  cover:id=>'/api/artwork/'+id,
  downloads:null
}
// The application sets its workspace before mounting; views consume capabilities and resources.
let workspace=onlineWorkspace
export function configureWorkspace(value=onlineWorkspace){workspace=value}
export function getWorkspace(){return workspace}

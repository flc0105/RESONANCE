import {useAppSession} from './app-session'

export const onlineWorkspace={
  online:true,
  homePath:()=>'/albums',
  useSession:useAppSession,
  details:(id,api)=>api('/tracks/'+encodeURIComponent(id)),
  lyrics:(id,api)=>api('/lyrics/'+encodeURIComponent(id)),
  cover:id=>'/api/artwork/'+id,
  downloads:null
}
// The application sets its workspace before mounting; views consume capabilities and resources.
let workspace=onlineWorkspace
export function configureWorkspace(value=onlineWorkspace){workspace=value}
export function getWorkspace(){return workspace}

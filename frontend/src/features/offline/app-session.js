import {useAppSession,createOnlineSession} from '../../app/session/app-session'
import {isOffline,eligible,access,enterOffline,enterOnline} from './state'
import {localTracks} from './provider'
import {useDownloads} from './downloads-store.js'

function createLocalSession({p,l,auth,error,signal}){
  function localAccessChanged(){if(!eligible()){p.clearSession();auth.value=false;enterOnline().catch(e=>{error.value=e.message})}}
  return {
    async bootstrap(){auth.value=eligible();if(auth.value){let tracks;try{tracks=await localTracks()}catch(e){if(signal.aborted)return;l.fail(e);tracks=[]}if(!signal.aborted)await p.restoreSession(tracks)}},
    accept:()=>{if(!signal.aborted)return enterOnline()},
    expire:()=>access(false),
    mount(){window.addEventListener('storage',localAccessChanged)},
    dispose(){window.removeEventListener('storage',localAccessChanged)}
  }
}

// Feature-level coordination: online keeps its original session, local has no API polling.
export function useOfflineAppSession(context){
  const offline=isOffline(),downloads=useDownloads(),{l}=context
  const session=useAppSession(context,ctx=>{
    const base=offline?createLocalSession(ctx):createOnlineSession(ctx,access)
    return {...base,expire(){downloads.reset();base.expire?.()},dispose(){downloads.reset();base.dispose()}}
  })
  async function switchMode(){if(downloads.busy()){l.notify('请等待下载完成或取消下载');return}try{await (offline?enterOnline():enterOffline())}catch(e){l.fail(e)}}
  return {...session,switchMode}
}

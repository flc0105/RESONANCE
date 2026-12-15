import {createNetworkPlayback} from '../playback/playback-source'
import {localResource,releaseLocal} from './provider'
import {temporaryCache} from './temporary'
import {clearTemporary} from './storage'

export function createLocalPlayback(){
  return {
    persistenceSuffix:'.offline',
    qualityId:state=>state.resource?.quality||state.current?.download_quality||'original',
    emptyMessage:'没有可播放的本地曲目',
    preparation:()=>'',
    load:track=>localResource(track.id),
    release:releaseLocal,
    artwork(track,resource){return resource?.track_id===track.id&&resource.artworkUrl?[{src:resource.artworkUrl,type:'image/jpeg'}]:[]}
  }
}

// Add complete-file caching to network playback without changing the network source.
let currentCache
export function createCachedNetworkPlayback(context){
  const network=createNetworkPlayback(context),cache=temporaryCache(context.mediaObservation)
  currentCache=cache
  return {...network,
    onAttach(resource,replace){
      cache.start(resource,url=>{
        const current=context.getResource()
        if(current?.track_id===resource.track_id)replace({...current,url,key:undefined,transport:'temporary',reason:'Playback Cache'})
      })
    },
    describe(track,quality,update,onError){network.describe(track,quality,data=>{
      const current=context.getResource()
      update(current?.transport==='temporary'?{...data,url:current.url,key:undefined,transport:'temporary',reason:'Playback Cache'}:data)
    },onError)},
    cancel(){cache.stop()},
    dispose(){cache.destroy?.();if(currentCache===cache)currentCache=null;network.dispose()}
  }
}
export async function clearPlaybackCache(){if(currentCache)await currentCache.clear();else await clearTemporary()}

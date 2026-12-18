import {defineStore} from 'pinia'
import {api} from '../../core/http/api'
let noticeTimer,errorTimer
export const useLibrary=defineStore('library',{
 state:()=>({stats:{tracks:0,albums:0,artists:0,libraries:[]},playlists:[],favorites:[],albumFavorites:[],counts:{},favoriteBusy:{},albumFavoriteBusy:{},albumFavoriteRevision:0,collectionRevision:0,listeningRevision:0,listeningIntervals:[],scan:{running:false},revision:0,refreshGeneration:0,libraryWrite:null,enabledLibraryIds:null,notice:'',noticeAction:null,error:'',dialog:null}),
 actions:{
  resetLibrarySnapshot(){this.libraryWrite=null;this.invalidateRefresh();this.enabledLibraryIds=null},
  invalidateRefresh(){this.refreshGeneration++},
  async saveLibraries(libraries){
   if(this.libraryWrite!==null)throw Error('Wait for current library operation')
   this.invalidateRefresh();const token=this.libraryWrite=this.refreshGeneration
   let result
   try{result=await api('/settings','PATCH',{libraries});return result}
   finally{
    if(token===this.libraryWrite){
     this.libraryWrite=null;this.invalidateRefresh()
     // A read invalidation (including our own SSE) cannot cancel a committed write.
     if(result?.libraries)this.applyLibrarySnapshot(result.libraries.filter(r=>r.enabled).map(r=>r.id),this.refreshGeneration)
    }
   }
  },
  applyLibrarySnapshot(ids,generation){
   if(generation===this.refreshGeneration&&this.libraryWrite===null)this.enabledLibraryIds=ids
  },
  async refresh(signal){
   const generation=++this.refreshGeneration
   const valid=()=>!signal?.aborted&&generation===this.refreshGeneration&&this.libraryWrite===null
   // Apply the library snapshot independently of collection reads, which may fail.
   const stats=api('/stats','GET',undefined,signal).then(s=>{if(valid()){this.stats=s;this.applyLibrarySnapshot(s.libraries.map(r=>r.id),generation)}})
   const collections=Promise.all([api('/playlists','GET',undefined,signal),api('/collection','GET',undefined,signal)]).then(([p,c])=>{if(valid()){this.playlists=p;this.favorites=c.favorites;this.albumFavorites=c.album_favorites;this.counts=c.counts}})
   const results=await Promise.allSettled([stats,collections])
   if(valid()&&results.some(r=>r.status==='fulfilled'))this.revision++
   const failed=results.find(r=>r.status==='rejected');if(failed)throw failed.reason
  },
  async refreshPlaylists(){this.playlists=await api('/playlists');this.collectionRevision++},
  async start(force=false,scope={}){const previous=this.scan,scan=await api('/scan','POST',{force,...scope});if(this.scan===previous)this.scan=scan},
  notify(s,action=null){clearTimeout(noticeTimer);this.notice=s;this.noticeAction=action;noticeTimer=setTimeout(()=>this.dismissNotice(),action?6000:3000)},dismissNotice(){clearTimeout(noticeTimer);this.notice='';this.noticeAction=null},fail(e){clearTimeout(errorTimer);this.error=e.message||String(e);errorTimer=setTimeout(()=>{this.error=''},6000)},
  choose(tracks){if(tracks?.length)this.dialog=tracks},
  async refreshAfterPlaylistWrite(playlist){
   try{await this.refreshPlaylists()}
   catch{
    // The write succeeded: keep the returned playlist usable even if the list refresh failed.
    const {items,...summary}=playlist,updated={...summary,count:items.length}
    this.playlists=[...this.playlists.filter(p=>p.id!==updated.id),updated].sort((a,b)=>a.id-b.id)
    this.collectionRevision++
    this.fail(new Error('歌单列表刷新失败，请刷新页面。'))
   }
  },
  async addTo(id){const ids=this.dialog?.map(t=>t.id);if(!ids?.length)return;const playlist=await api('/playlists/'+id+'/items','POST',{track_ids:ids});this.dialog=null;this.notify('已加入歌单');await this.refreshAfterPlaylistWrite(playlist)},
  async create(name){const p=await api('/playlists','POST',{name});await this.refreshAfterPlaylistWrite(p);return p},
  async toggleFavorite(id){if(this.favoriteBusy[id])return;this.favoriteBusy[id]=true;try{const value=!this.favorites.includes(id);await api('/favorites/'+encodeURIComponent(id),'PUT',{favorite:value});this.favorites=value?[...this.favorites,id]:this.favorites.filter(x=>x!==id);this.collectionRevision++;this.notify(value?'已收藏':'已取消收藏')}catch(e){this.fail(e)}finally{delete this.favoriteBusy[id]}},
  async toggleAlbumFavorite(id){if(this.albumFavoriteBusy[id])return;this.albumFavoriteBusy[id]=true;try{const value=!this.albumFavorites.includes(id);await api('/albums/'+encodeURIComponent(id)+'/favorite','PUT',{favorite:value});this.albumFavorites=value?[...this.albumFavorites,id]:this.albumFavorites.filter(x=>x!==id);this.albumFavoriteRevision++;this.notify(value?'已收藏专辑':'已取消收藏专辑')}catch(e){this.fail(e)}finally{delete this.albumFavoriteBusy[id]}},
  async recordPlay(event){const r=await api('/play-events','POST',event);this.counts[r.id]=Math.max(this.counts[r.id]||0,r.count);this.listeningIntervals=event.segments.map(({start,end})=>({start,end}));this.listeningRevision++;return r}
 }
})

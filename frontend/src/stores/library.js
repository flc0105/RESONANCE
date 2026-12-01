import {defineStore} from 'pinia'
import {api} from '../api'
let noticeTimer
export const useLibrary=defineStore('library',{
 state:()=>({stats:{tracks:0,albums:0,artists:0,roots:[]},playlists:[],favorites:[],counts:{},favoriteBusy:{},collectionRevision:0,scan:{running:false},revision:0,notice:'',noticeAction:null,error:'',dialog:null}),
 actions:{
  async refresh(signal){const [s,p,c]=await Promise.all([api('/stats','GET',undefined,signal),api('/playlists','GET',undefined,signal),api('/collection','GET',undefined,signal)]);if(signal?.aborted)return;this.stats=s;this.playlists=p;this.favorites=c.favorites;this.counts=c.counts;this.revision++},
  async refreshPlaylists(){this.playlists=await api('/playlists');this.collectionRevision++},
  async poll(signal){const was=this.scan.running,scan=await api('/scan','GET',undefined,signal);if(signal?.aborted)return;this.scan=scan;if(was&&!this.scan.running){await this.refresh(signal);if(signal?.aborted)return;this.notify('扫描结束：'+this.scan.processed+' 个文件')}},
  async start(force=false){this.scan=await api('/scan','POST',{force});if(!this.scan.running)await this.refresh()},
  notify(s,action=null){clearTimeout(noticeTimer);this.notice=s;this.noticeAction=action;noticeTimer=setTimeout(()=>this.dismissNotice(),action?6000:3000)},dismissNotice(){clearTimeout(noticeTimer);this.notice='';this.noticeAction=null},fail(e){this.error=e.message||String(e);setTimeout(()=>{this.error=''},6000)},
  choose(tracks){if(tracks?.length)this.dialog=tracks},
  async addTo(id){const ids=this.dialog?.map(t=>t.id);if(!ids?.length)return;await api('/playlists/'+id+'/items','POST',{track_ids:ids});this.dialog=null;await this.refreshPlaylists();this.notify('已加入歌单')},
  async create(name){const p=await api('/playlists','POST',{name});await this.refreshPlaylists();return p},
  async toggleFavorite(id){if(this.favoriteBusy[id])return;this.favoriteBusy[id]=true;try{const value=!this.favorites.includes(id);await api('/favorites/'+encodeURIComponent(id),'PUT',{favorite:value});this.favorites=value?[...this.favorites,id]:this.favorites.filter(x=>x!==id);this.collectionRevision++;this.notify(value?'已收藏':'已取消收藏')}catch(e){this.fail(e)}finally{delete this.favoriteBusy[id]}},
  async recordPlay(event){const r=await api('/play-events','POST',event);this.counts[r.id]=Math.max(this.counts[r.id]||0,r.count);return r}
 }
})

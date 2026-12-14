import {defineStore} from 'pinia'
import {api} from '../../core/http/api'
import {queueState,currentTrack,upNextIndices,upNextTracks,queuePosition,queueView} from './queue-state.js'
import {defaultStreaming} from './stream-quality.js'

const endpoint='/playback/native'
export const nativeRequest=(path,method='GET',data,signal)=>api(endpoint+path,method,data,signal)
const pending=new WeakMap()
const initial=()=>({...queueState(),epoch:null,revision:-1,stateRevision:-1,queueRevision:0,generation:0,playing:false,position:0,duration:0,volume:.2,loading:false,error:'',native:{settings:{mpvPath:'',device:null,exclusive:false,volumes:{}},runtime:null},resource:null,resourceError:null,preparation:'',fadeEnabled:false,capabilities:{},streamSettings:{...defaultStreaming},browser:{},outputProbePending:false})
export const useNativePlayer=defineStore('native-player',{
 state:initial,
 getters:{current:currentTrack,upNextIndices,upNext:upNextTracks,queuePosition,queueView,qualityId:()=> 'original'},
 actions:{
  applyState(value){if(!value||!value.epoch)return;const same=this.epoch===value.epoch;if(same&&value.revision<this.stateRevision)return;const preserve=same&&this.generation===value.generation&&this.revision>value.revision;this.$patch({...value,stateRevision:value.revision,...(preserve?{position:this.position,revision:this.revision}:{})})},
  applyPosition(value){if(value?.epoch===this.epoch&&value.generation===this.generation&&value.revision>=this.revision){this.position=value.position;this.revision=value.revision}},
  async refresh(){const value=await nativeRequest('/state');this.applyState(value);return value},
  command(action,data={}){const run=async()=>{try{const state=await nativeRequest('/command','POST',{action,...data});this.applyState(state);return state}catch(e){this.error=e.message;try{const error=this.error;await this.refresh();this.error=error}catch{};return null}};const next=(pending.get(this)||Promise.resolve()).then(run);pending.set(this,next);return next},
  playTrack(items,i=0){const t=items[i];if(t?.id===this.current?.id)return this.toggle();if(t&&t.available!==0)return this.playList(items,i)},
  playList(items,i=0,shuffle=this.shuffle){return this.command('play_list',{ids:items.map(t=>t.id),index:i,shuffle})},
  startRandom(selection,isCurrent=()=>true,loaded=null){if(!isCurrent())return;if(loaded&&loaded.length<=100)return this.playList(loaded,null,true);return this.command('random',{selection})},
  playQueueItem(i){return i===this.index?this.toggle():this.command('play_item',{index:i,queueRevision:this.queueRevision})},
  add(items,next=false){return this.command('add',{ids:items.map(t=>t.id),next})},
  remove(i){return this.command('remove',{index:i,queueRevision:this.queueRevision})},
  move(i,d){return this.command('move',{index:i,delta:d,queueRevision:this.queueRevision})},
  next(){return this.command('next')},prev(){return this.command('prev')},toggle(){return this.command('toggle')},resume(){return this.command('resume')},pause(){return this.command('pause')},reset(){return this.command('reset')},
  seek(position){return this.command('seek',{position:Number(position)})},setVolume(volume){return this.command('volume',{volume:Number(volume)})},toggleShuffle(){return this.command('shuffle')},cycleRepeat(){return this.command('repeat')},
  refreshOutput(){return this.refresh().catch(e=>{this.error=e.message})},loadStreamingSettings(){},setQuality(){},setFadeEnabled(){},
 }
})
